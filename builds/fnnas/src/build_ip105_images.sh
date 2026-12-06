#!/bin/bash
# Build new image files only. Never flashes eMMC or formats a SATA disk.
set -euo pipefail
export LC_ALL=C
[ "$(id -u)" = 0 ] || { echo 'Run with sudo' >&2; exit 1; }
ASSETS=$(cd "$(dirname "$0")" && pwd)
DISTRO=${DISTRO:-fnnas}
[ "$DISTRO" = fnnas ] || { echo "This entry point only builds fnnas" >&2; exit 2; }
VERSION=${VERSION:-$(date +%Y%m%d-%H%M%S)}
[[ "$VERSION" =~ ^[a-zA-Z0-9_-]+$ ]] || exit 2
OUT=${OUT:-/data/disk_sea/logcode/honghe_rk3588/output}
BACKUP=${BACKUP:-/data/disk_sea/logcode/honghe_rk3588/backup}
STOCK_DTB=${STOCK_DTB:-/data/disk_sea/logcode/honghe_rk3588/dts/fdt.dtb}
UBUNTU_BASE=${UBUNTU_BASE:-/data/disk_sea/logcode/ai_ids/images/Orangepi5plus_1.2.2_ubuntu_jammy_server_linux6.1.99.img}
FN_BASE=${FN_BASE:-/data/disk_sea/logcode/fnnas/fnnas-arm64/fnnas-official-arm64-image_rockchip_1253.img}
DATA_UUID=${DATA_UUID:-}
INSTALL_MEDIA_TOOLS=${INSTALL_MEDIA_TOOLS:-0}
case "$DISTRO" in ubuntu|fnnas|both) ;; *) exit 2;; esac
for tool in python3 losetup mount umount sfdisk sgdisk tune2fs e2fsck resize2fs dtc fdtget mkimage sha256sum; do command -v "$tool" >/dev/null; done
for file in gpt_loader_16M.img uboot.img trust.img; do test -s "$BACKUP/$file"; done
test -s "$STOCK_DTB"
mkdir -p "$OUT"
WORK=$(mktemp -d "$OUT/.build-$VERSION-XXXXXX")
uloop=; floop=; built=()
cleanup() {
 local path
 for path in "$WORK/mnt-ubuntu/proc" "$WORK/mnt-ubuntu/dev" "$WORK/mnt-fn-root/proc" "$WORK/mnt-fn-root/dev" "$WORK/mnt-fn-source" "$WORK/mnt-fn-boot" "$WORK/mnt-fn-root" "$WORK/mnt-ubuntu"; do
  if mountpoint -q "$path"; then umount "$path" || return; fi
 done
 [ -z "$uloop" ] || losetup -d "$uloop"
 [ -z "$floop" ] || losetup -d "$floop"
 for path in "$WORK"/mnt-*; do [ ! -d "$path" ] || rmdir "$path"; done
 rmdir "$WORK"
}
trap cleanup EXIT
mkdir -p "$WORK/mnt-ubuntu" "$WORK/mnt-fn-root" "$WORK/mnt-fn-boot" "$WORK/mnt-fn-source"
UBUNTU="$OUT/ubuntu_22.04_honghe_rk3588_dhcp_$VERSION.img"
FN="$OUT/fnnas_honghe_rk3588_dhcp_$VERSION.img"
prepare_ubuntu() {
 test ! -e "$UBUNTU"; test -s "$UBUNTU_BASE"
 cp --reflink=auto --sparse=always "$UBUNTU_BASE" "$UBUNTU"
 if [ "$(sfdisk -J "$UBUNTU" | python3 -c 'import json,sys; print(json.load(sys.stdin)["partitiontable"]["label"])')" = dos ]; then
  read -r first last < <(sfdisk -J "$UBUNTU" | python3 -c 'import json,sys; p=json.load(sys.stdin)["partitiontable"]["partitions"][0]; print(p["start"],p["start"]+p["size"]-1)')
  truncate -s +1M "$UBUNTU"
  sgdisk --mbrtogpt --clear --new="1:$first:$last" --typecode=1:8300 --change-name=1:rootfs --attributes=1:set:2 "$UBUNTU"
 fi
 if [ "$INSTALL_MEDIA_TOOLS" = 1 ]; then
  # The supplied server image is nearly full; reserve room for A/V packages.
  first=$(sfdisk -J "$UBUNTU" | python3 -c 'import json,sys; p=json.load(sys.stdin)["partitiontable"]["partitions"]; assert len(p)==1; print(p[0]["start"])')
  truncate -s +2G "$UBUNTU"
  sgdisk -e --delete=1 --new="1:$first:0" --typecode=1:8300 --change-name=1:rootfs --attributes=1:set:2 "$UBUNTU"
 fi
 sgdisk --verify "$UBUNTU"
 uloop=$(losetup --find --show --partscan "$UBUNTU");udevadm settle
 if [ "$INSTALL_MEDIA_TOOLS" = 1 ]; then
  e2fsck -pf "${uloop}p1" || [ "$?" = 1 ]
  resize2fs "${uloop}p1"
 fi
 tune2fs -U random "${uloop}p1"
 mount "${uloop}p1" "$WORK/mnt-ubuntu"
 built+=("$UBUNTU")
}
prepare_fn() {
 command -v btrfstune >/dev/null
 test ! -e "$FN";test -s "$FN_BASE"
 if [ -n "${FN_BASE_SHA256:-}" ]; then
  [[ "$FN_BASE_SHA256" =~ ^[0-9a-f]{64}$ ]]
  printf '%s  %s\n' "$FN_BASE_SHA256" "$FN_BASE" | sha256sum -c -
 fi
 cp --reflink=auto --sparse=always "$FN_BASE" "$FN"
 sgdisk -G "$FN"
 floop=$(losetup --find --show --partscan "$FN");udevadm settle
 btrfstune -f -u "${floop}p2";tune2fs -U random "${floop}p1"
 mount "${floop}p2" "$WORK/mnt-fn-root";mount "${floop}p1" "$WORK/mnt-fn-boot"
 built+=("$FN")
}
install_data_mount() {
 local root="$1"
 if [ -n "$DATA_UUID" ]; then
  [[ "$DATA_UUID" =~ ^[a-fA-F0-9-]+$ ]] || exit 2
  mkdir -p "$root/data"
  printf 'UUID=%s /data ext4 defaults,noatime,nofail,x-systemd.device-timeout=10s 0 2\n' "$DATA_UUID" >> "$root/etc/fstab"
 fi
 install -D -m 755 "$ASSETS/honghe-record.sh" "$root/usr/local/bin/honghe-record"
}
save_dts() {
 local boot="$1" flavor="$2" root="$3"
 local dir="$OUT/dts-$flavor-$VERSION"
 mkdir -p "$dir"
 cp "$boot/dtb/rockchip/rk3588-honghe-e088.dtb" "$dir/"
 cp "$boot/dtb/rockchip/rk3588-orangepi-5-plus.dtb" "$dir/native-orangepi-5-plus.dtb"
 cp "$STOCK_DTB" "$dir/stock-honghe.dtb"
 if [ -f "$root/var/lib/dpkg/status" ]; then cp "$root/var/lib/dpkg/status" "$dir/package-status.txt"; fi
 find "$boot" -maxdepth 1 -name 'config-*' -type f -exec cp '{}' "$dir/" \;
 dtc -q -I dtb -O dts "$dir/rk3588-honghe-e088.dtb" -o "$dir/rk3588-honghe-e088.dts"
}
install_network() {
    local root="$1" driver="$2"
    install -D -m 755 "$ASSETS/honghe-poe-network.sh" "$root/usr/local/sbin/honghe-poe-network"
    install -D -m 644 "$ASSETS/honghe-poe-network.service" "$root/etc/systemd/system/honghe-poe-network.service"
    mkdir -p "$root/etc/NetworkManager/system-connections" "$root/etc/NetworkManager/conf.d" "$root/etc/modules-load.d" "$root/etc/systemd/system/multi-user.target.wants"
    cat > "$root/etc/NetworkManager/conf.d/20-honghe.conf" <<'EOF'
[main]
no-auto-default=*
EOF
    cat > "$root/etc/NetworkManager/system-connections/honghe-poe-bond.nmconnection" <<'EOF'
[connection]
id=honghe-poe-bond
uuid=7bb4e1f6-e088-4358-8a05-192168010105
type=bond
interface-name=bond0
autoconnect=true
autoconnect-slaves=1

[bond]
mode=active-backup
miimon=100

[ipv4]
method=auto
dhcp-client-id=mac
may-fail=false

[ipv6]
method=disabled
EOF
    chmod 600 "$root/etc/NetworkManager/system-connections/honghe-poe-bond.nmconnection"
    install -D -m 755 "$ASSETS/honghe-network-display.sh" "$root/usr/local/sbin/honghe-network-display"
    install -D -m 644 "$ASSETS/honghe-network-display.service" "$root/etc/systemd/system/honghe-network-display.service"
    install -D -m 755 "$ASSETS/honghe-network-motd.sh" "$root/etc/update-motd.d/99-honghe-network"
    ln -sfn ../honghe-network-display.service "$root/etc/systemd/system/multi-user.target.wants/honghe-network-display.service"
    if ! grep -q 'HongHe IP' "$root/etc/issue" 2>/dev/null; then
        printf '\nHongHe IP (DHCP): \\4{bond0}\n\n' >> "$root/etc/issue"
    fi
    printf '%s\nbonding\n' "$driver" > "$root/etc/modules-load.d/honghe-network.conf"
    ln -sfn ../honghe-poe-network.service "$root/etc/systemd/system/multi-user.target.wants/honghe-poe-network.service"
    ln -sfn /lib/systemd/system/NetworkManager.service "$root/etc/systemd/system/multi-user.target.wants/NetworkManager.service"
    mkdir -p "$root/etc/systemd/system/getty.target.wants"
    # The supplied rootfs enables an ARM PL011 console absent on this RK3588.
    for link in "$root/etc/systemd/system/"*.wants/{serial-getty,getty}@ttyAMA0.service; do
        [ ! -L "$link" ] || rm "$link"
    done
    ln -sfn /dev/null "$root/etc/systemd/system/serial-getty@ttyAMA0.service"
    ln -sfn /dev/null "$root/etc/systemd/system/getty@ttyAMA0.service"
    ln -sfn /lib/systemd/system/serial-getty@.service "$root/etc/systemd/system/getty.target.wants/serial-getty@ttyS2.service"
    mkdir -p "$root/etc/systemd/system/serial-getty@ttyS2.service.d"
    cat > "$root/etc/systemd/system/serial-getty@ttyS2.service.d/baud.conf" <<'EOF'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --noclear -L %I 1500000 vt100
EOF
    if [ -f "$ASSETS/honghe-fan-cycle.py" ] && [ -f "$ASSETS/fan-cycle.json" ]; then
        install -D -m 755 "$ASSETS/honghe-fan-cycle.py" "$root/usr/local/sbin/honghe-fan-cycle"
        install -D -m 644 "$ASSETS/fan-cycle.json" "$root/etc/honghe/fan-cycle.json"
        install -D -m 644 "$ASSETS/honghe-fan-cycle.service" "$root/etc/systemd/system/honghe-fan-cycle.service"
        ln -sfn ../honghe-fan-cycle.service "$root/etc/systemd/system/multi-user.target.wants/honghe-fan-cycle.service"
    fi
    printf 'HongHe RK3588: POE active-backup bond0, IPv4 DHCP; address displayed on HDMI and serial\n' > "$root/etc/honghe-image-info"
}

boot_script() {
    local boot="$1" kernel="$2" initrd="$3" rootarg="$4" fstype="$5" cpuargs="$6"
    local consoleargs='console=tty1 console=ttyS2,1500000'
    local panicargs='panic=10'
    if [ "$fstype" = btrfs ] && [ "${FN_EARLY_CONSOLE_ONLY:-0}" = 1 ]; then
        consoleargs='console=tty1'
    fi
    if [ "$fstype" = btrfs ] && [ "${FN_RESCUE_SHELL:-0}" = 1 ]; then
        [ "${FN_EARLY_CONSOLE_ONLY:-0}" = 0 ] || { echo 'Rescue shell requires UART2' >&2; return 2; }
        # Debian initramfs panic= disallows a shell and triggers reboot/halt.
        consoleargs='console=ttyS2,1500000'
        panicargs=''
        cpuargs="$cpuargs break=top"
    fi
    mkdir -p "$boot/dtb/rockchip"
    # Replace inherited extlinux/rescue entries with the same verified arguments.
    if [ -d "$boot/extlinux" ]; then mv "$boot/extlinux" "$boot/extlinux.pre-ip105"; fi
    cat > "$boot/boot.cmd" <<EOF
# HongHe RK3588 IP105 image. Original signed U-Boot is kept intact.
setenv kernel_addr_r 0x02080000
setenv fdt_addr_r 0x08300000
setenv ramdisk_addr_r 0x0a200000
setenv bootargs "root=$rootarg rootfstype=$fstype rw rootwait $consoleargs earlycon=uart8250,mmio32,0xfeb50000 irqchip.gicv3_pseudo_nmi=0 net.ifnames=0 loglevel=4 no_console_suspend $panicargs $cpuargs"
echo "HongHe RK3588: booting $kernel, POE bond uses DHCP"
if load \${devtype} \${devnum}:1 \${kernel_addr_r} \${prefix}$kernel; then
  initrd_param="-"
  if [ -n "$initrd" ] && load \${devtype} \${devnum}:1 \${ramdisk_addr_r} \${prefix}$initrd; then
    initrd_param="\${ramdisk_addr_r}"
  fi
  if load \${devtype} \${devnum}:1 \${fdt_addr_r} \${prefix}dtb/rockchip/rk3588-honghe-e088.dtb; then
    fdt addr \${fdt_addr_r}
    fdt resize 65536
    booti \${kernel_addr_r} \${initrd_param} \${fdt_addr_r}
  fi
fi
echo "HongHe boot failed: check kernel/initrd/DTB paths above"
EOF
    mkimage -C none -A arm64 -T script -d "$boot/boot.cmd" "$boot/boot.scr"
    mkdir -p "$boot/extlinux"
    local prefix='/'
    if [ "$fstype" = ext4 ]; then prefix=/boot/; fi
    local initrd_entry=""
    if [ -n "$initrd" ]; then
        initrd_entry="    initrd $prefix$initrd"
    fi
    cat > "$boot/extlinux/extlinux.conf" <<EOF
default HongHe-DHCP
timeout 30

label HongHe-DHCP
    menu label HongHe RK3588 DHCP
    kernel $prefix$kernel
$initrd_entry
    fdt ${prefix}dtb/rockchip/rk3588-honghe-e088.dtb
    append root=$rootarg rootfstype=$fstype rw rootwait $consoleargs earlycon=uart8250,mmio32,0xfeb50000 irqchip.gicv3_pseudo_nmi=0 net.ifnames=0 loglevel=4 no_console_suspend $panicargs $cpuargs
EOF
}


if [ "$DISTRO" != fnnas ]; then
 prepare_ubuntu
echo 'Adapting Ubuntu using the DTB supplied with its 6.1.99 vendor kernel'
python3 "$ASSETS/adapt_honghe_dtb.py" --base "$WORK/mnt-ubuntu/boot/dtb/rockchip/rk3588-orangepi-5-plus.dtb" --stock "$STOCK_DTB" --flavor ubuntu-6.1.99 --out "$WORK/mnt-ubuntu/boot/dtb/rockchip/rk3588-honghe-e088.dtb"
install_network "$WORK/mnt-ubuntu" r8168
chmod 600 "$WORK/mnt-ubuntu/etc/netplan/"*.yaml
uuid=$(blkid -s UUID -o value "${uloop}p1")
printf 'UUID=%s / ext4 defaults,noatime 0 1\ntmpfs /tmp tmpfs defaults,nosuid 0 0\n' "$uuid" > "$WORK/mnt-ubuntu/etc/fstab"
boot_script "$WORK/mnt-ubuntu/boot" Image uInitrd "UUID=$uuid" ext4 ''
printf 'verbosity=7\nconsole=serial\nfdtfile=rockchip/rk3588-honghe-e088.dtb\nrootdev=UUID=%s\nrootfstype=ext4\n' "$uuid" > "$WORK/mnt-ubuntu/boot/orangepiEnv.txt"

 install_data_mount "$WORK/mnt-ubuntu"
 install -D -m 755 "$ASSETS/honghe-audio-init.sh" "$WORK/mnt-ubuntu/usr/local/sbin/honghe-audio-init"
 install -D -m 644 "$ASSETS/honghe-audio-init.service" "$WORK/mnt-ubuntu/etc/systemd/system/honghe-audio-init.service"
 ln -sfn ../honghe-audio-init.service "$WORK/mnt-ubuntu/etc/systemd/system/multi-user.target.wants/honghe-audio-init.service"
 if [ "$INSTALL_MEDIA_TOOLS" = 1 ]; then
  root="$WORK/mnt-ubuntu"
  mount --bind /dev "$root/dev"
  mount -t proc proc "$root/proc"
  if [ -e "$root/usr/sbin/policy-rc.d" ]; then mv "$root/usr/sbin/policy-rc.d" "$root/usr/sbin/policy-rc.d.pre-honghe-build"; fi
  printf '#!/bin/sh\nexit 101\n' > "$root/usr/sbin/policy-rc.d"
  chmod 755 "$root/usr/sbin/policy-rc.d"
  test ! -e "$root/etc/resolv.conf.pre-honghe-build"
  mv "$root/etc/resolv.conf" "$root/etc/resolv.conf.pre-honghe-build"
  cp /etc/resolv.conf "$root/etc/resolv.conf"
  chroot "$root" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get -o APT::Update::Error-Mode=any update
  chroot "$root" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold install -y --no-install-recommends ffmpeg gstreamer1.0-tools gstreamer1.0-alsa gstreamer1.0-plugins-base-apps gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-libav
  chroot "$root" apt-get clean
  rm "$root/etc/resolv.conf";mv "$root/etc/resolv.conf.pre-honghe-build" "$root/etc/resolv.conf"
  rm "$root/usr/sbin/policy-rc.d"
  if [ -e "$root/usr/sbin/policy-rc.d.pre-honghe-build" ]; then mv "$root/usr/sbin/policy-rc.d.pre-honghe-build" "$root/usr/sbin/policy-rc.d"; fi
  umount "$root/proc";umount "$root/dev"
 fi
 save_dts "$WORK/mnt-ubuntu/boot" ubuntu-6.1.99 "$WORK/mnt-ubuntu"
fi
if [ "$DISTRO" != ubuntu ]; then
 prepare_fn
echo 'Adapting FnNAS using matching 6.18 kernel and module set'
fnboot="$WORK/mnt-fn-boot"
if [ -f "$fnboot/vmlinuz" ]; then
    fn_kernel=$(basename "$(readlink -f "$fnboot/vmlinuz")")
else
    fn_kernel=$(find "$fnboot" -maxdepth 1 -type f -name 'vmlinuz-*' -printf '%f\n' | sort -V | tail -n 1)
fi
kernel_release=${fn_kernel#vmlinuz-}
fn_initrd=""
if [ -f "$fnboot/uInitrd" ]; then
    fn_initrd="uInitrd"
elif [ -f "$fnboot/initrd.img" ]; then
    fn_initrd="initrd.img"
fi
echo "Detected FnNAS kernel: $fn_kernel, initrd: ${fn_initrd:-none}"
test -s "$fnboot/$fn_kernel"
test -s "$fnboot/dtb/rockchip/rk3588-orangepi-5-plus.dtb"
mkdir -p "$fnboot/dtb/rockchip"
python3 "$ASSETS/adapt_honghe_dtb.py" --base "$fnboot/dtb/rockchip/rk3588-orangepi-5-plus.dtb" --stock "$STOCK_DTB" --flavor fnnas-6.18 --out "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb"
if [ "${FN_ANALOG_AUDIO:-0}" = 1 ]; then
    python3 "$ASSETS/adapt_fnnas_audio.py" --base "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" --stock "$STOCK_DTB" --out "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb"
    bash "$ASSETS/install_fnnas_audio.sh" "$WORK/mnt-fn-root"
fi
if [ "${FN_EARLY_CONSOLE_ONLY:-0}" = 1 ]; then
    # Diagnostic only: isolate late UART2 setup while retaining polled earlycon.
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /serial@feb50000 status disabled
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /chosen honghe,console-mode early-only
    fdtput -d "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /chosen stdout-path
fi
if [ "${FN_DISABLE_USBDP_PHY:-0}" = 1 ]; then
    [ "${FN_DISABLE_DWC3:-0}" = 1 ] || { echo 'USB/DP PHY isolation requires DWC3 isolation' >&2; exit 2; }
    for path in /phy@fed80000 /phy@fed90000; do
        fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" "$path" status disabled
    done
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /chosen honghe,usbdp-phy-mode disabled-for-diagnosis
fi
if [ "${FN_DISABLE_DWC3:-0}" = 1 ]; then
    # Diagnostic only: retain PHY modules but bypass both DWC3 core probes.
    # The independent EHCI/OHCI USB2 controllers remain enabled.
    for path in /usb@fc000000 /usb@fc400000; do
        fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" "$path" status disabled
    done
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /chosen honghe,dwc3-mode disabled-for-diagnosis
fi
if [ "${FN_DISABLE_GMAC:-0}" = 1 ]; then
    # Diagnostic only: bypass the GMAC wired to OPS, not the front PCIe NICs.
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /ethernet@fe1b0000 status disabled
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /chosen honghe,gmac-mode disabled-for-diagnosis
fi
if [ "${FN_RESCUE_SHELL:-0}" = 1 ]; then
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /chosen honghe,initramfs-mode rescue-shell
fi
if [ "${FN_DISABLE_PCIE3:-0}" = 1 ]; then
    # Diagnostic only: both front RTL8111H NICs will be unavailable.
    for path in /pcie@fe150000 /pcie@fe160000; do
        fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" "$path" status disabled
    done
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /chosen honghe,pcie3-mode disabled-for-diagnosis
fi
if [ "${FN_HEADLESS:-0}" = 1 ]; then
    # Fault isolation only: bypass display component binding, keep serial/NAS.
    for path in /display-subsystem /vop@fdd90000 /hdmi@fde80000 /hdmi@fdea0000; do
        fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" "$path" status disabled
    done
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /chosen honghe,display-mode headless
fi
if [ "${FN_DISABLE_GPU:-0}" = 1 ]; then
    # Isolate the Mali 3D core without disabling the VOP/HDMI scanout path.
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /gpu@fb000000 status disabled
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /chosen honghe,gpu-mode disabled-for-diagnosis
fi
install_network "$WORK/mnt-fn-root" r8169
# The donor userspace fan launcher expects a board.json fan array. HongHe uses
# its DT thermal cooling device plus the independently maintained cycle service.
ln -sfn /dev/null "$WORK/mnt-fn-root/etc/systemd/system/pwm-fancontrol.service"
if [ "${FN_AUTO_DIAG:-0}" = 1 ]; then
    [ "${FN_RESCUE_SHELL:-0}" = 1 ] || { echo 'Automatic diagnostics require rescue serial console' >&2; exit 2; }
    command -v unmkinitramfs >/dev/null
    command -v cpio >/dev/null
    source_initrd=$(readlink -f "$fnboot/uInitrd")
    unmkinitramfs "$fnboot/initrd.img-6.18.18-trim" "$WORK/diag-extracted"
    init="$WORK/diag-extracted/init"
    [ -f "$init" ] || init="$WORK/diag-extracted/main/init"
    mkdir -p "$WORK/diag-overlay/scripts"
    python3 - "$init" "$WORK/diag-overlay/init" <<'PY'
import pathlib, sys
text=pathlib.Path(sys.argv[1]).read_text()
marker='\nmaybe_break top\n'
assert text.count(marker)==1, 'Unexpected initramfs init layout'
pathlib.Path(sys.argv[2]).write_text(text.replace(marker, '\n/scripts/honghe-autodiag\nmaybe_break top\n'))
PY
    chmod 755 "$WORK/diag-overlay/init"
    install -m 755 "$ASSETS/honghe-autodiag.sh" "$WORK/diag-overlay/scripts/honghe-autodiag"
    diag_root=$(dirname "$init")
    cp "$WORK/diag-overlay/init" "$diag_root/init"
    install -m 755 "$ASSETS/honghe-autodiag.sh" "$diag_root/scripts/honghe-autodiag"
    # Repack one complete archive; preserve the extracted file modes/modules.
    (cd "$diag_root"; find . -print0 | cpio --null -o -H newc --owner=0:0) | gzip -1 > "$WORK/diag-initrd"
    mkimage -A arm64 -O linux -T ramdisk -C gzip -n 'HongHe automatic diagnostics' -d "$WORK/diag-initrd" "$source_initrd"
    cp "$WORK/diag-initrd" "$fnboot/initrd.img-6.18.18-trim"
    fdtput -t s "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /chosen honghe,initramfs-mode automatic-diagnostics
    # These paths are newly created within this build's private work directory.
    rm -rf "$WORK/diag-extracted" "$WORK/diag-overlay"
    rm "$WORK/diag-initrd"
fi
uuid=$(blkid -s UUID -o value "${floop}p2")
bootuuid=$(blkid -s UUID -o value "${floop}p1")
printf 'UUID=%s / btrfs defaults,noatime 0 0\nUUID=%s /boot ext4 defaults,noatime 0 2\ntmpfs /tmp tmpfs defaults,nosuid 0 0\n' "$uuid" "$bootuuid" > "$WORK/mnt-fn-root/etc/fstab"
fn_rootarg="UUID=$uuid"
if [ -z "$fn_initrd" ]; then
    # Without initramfs the kernel resolves PARTUUID, not filesystem UUID.
    # All drivers needed to mount eMMC/Btrfs must therefore be built in.
    kernel_config="$fnboot/config-$kernel_release"
    for option in CONFIG_MMC CONFIG_MMC_BLOCK CONFIG_MMC_SDHCI CONFIG_MMC_SDHCI_OF_DWCMSHC CONFIG_BTRFS_FS; do
        grep -qx "$option=y" "$kernel_config" || { echo "No initramfs and $option is not built in" >&2; exit 2; }
    done
    # fnOS initialization can rewrite GPT IDs. With no initramfs, a fixed
    # PARTUUID then leaves the next boot waiting forever. This image targets
    # onboard eMMC; require its native mmc0 alias and use the block device.
    test "$(fdtget "$fnboot/dtb/rockchip/rk3588-honghe-e088.dtb" /aliases mmc0)" = /mmc@fe2e0000
    fn_rootarg=/dev/mmcblk0p2
fi
if [ -n "$fn_initrd" ]; then
    if [ "$(readlink -f "$fnboot/$fn_initrd")" != "$fnboot/$fn_initrd-$kernel_release" ]; then
        cp --remove-destination "$fnboot/$fn_initrd" "$fnboot/$fn_initrd-$kernel_release"
    fi
    fn_initrd="$fn_initrd-$kernel_release"
fi
boot_script "$fnboot" "$fn_kernel" "$fn_initrd" "$fn_rootarg" btrfs "${FN_BOOT_EXTRA_ARGS:-}"
for tool in python3 mkimage fdtget; do
    test -x "$WORK/mnt-fn-root/usr/bin/$tool" || { echo "Kernel update hook requires $tool in the image" >&2; exit 2; }
done
install -D -m 755 "$ASSETS/zzzz-honghe-boot" "$WORK/mnt-fn-root/etc/kernel/postinst.d/zzzz-honghe-boot"
# Keep the vendor initramfs hook from appending a directive to this menu.
sed -i '1i# initrd is managed by the HongHe kernel hook' "$fnboot/extlinux/extlinux.conf"
if [ "${FN_BOOT_OBSERVER:-0}" = 1 ]; then
    install -D -m 755 "$ASSETS/honghe-boot-observer.sh" "$WORK/mnt-fn-root/usr/local/sbin/honghe-boot-observer"
    install -D -m 644 "$ASSETS/honghe-boot-observer.service" "$WORK/mnt-fn-root/etc/systemd/system/honghe-boot-observer.service"
    mkdir -p "$WORK/mnt-fn-root/etc/systemd/system/sysinit.target.wants"
    ln -sfn ../honghe-boot-observer.service "$WORK/mnt-fn-root/etc/systemd/system/sysinit.target.wants/honghe-boot-observer.service"
fi
if [ "${FN_DIAG_NO_PLYMOUTH:-0}" = 1 ] || [ "${FN_DISABLE_PLYMOUTH:-0}" = 1 ]; then
    # Keep both normal and diagnostic serial consoles free of splash ownership.
    for unit in "$WORK/mnt-fn-root/"{lib,usr/lib}/systemd/system/plymouth*.service; do
        [ -f "$unit" ] || continue
        ln -sfn /dev/null "$WORK/mnt-fn-root/etc/systemd/system/$(basename "$unit")"
    done
    printf 'no-plymouth\n' > "$WORK/mnt-fn-root/etc/honghe/console-mode"
fi
if [ -n "${FN_MALI_DEB:-}" ]; then
    bash "$ASSETS/install_fnnas_mali.sh" "$WORK/mnt-fn-root" "$FN_MALI_DEB" "${FN_MALI_SHA256:?Mali package SHA256 required}"
fi
# Suppress donor-board GPIO initialization; DTB now owns the measured enable pins.
printf '{"model":"HiteVision HongHe E088","gpio":[]}\n' > "$fnboot/board.json"
if [ -f "$fnboot/fnEnv.txt" ]; then
    cat > "$fnboot/fnEnv.txt" <<EOF
verbosity=1
bootlogo=false
console=both
extraargs=cma=256M
fdtfile=rockchip/rk3588-honghe-e088.dtb
kernelfile=$fn_kernel
EOF
fi
if [ -f "$WORK/mnt-fn-root/etc/rc.local" ]; then
    mv "$WORK/mnt-fn-root/etc/rc.local" "$WORK/mnt-fn-root/etc/rc.local.pre-ip105"
fi

 install_data_mount "$WORK/mnt-fn-root"
 bash "$ASSETS/reset_fnnas_image_identity.sh" "$WORK/mnt-fn-root"
 save_dts "$WORK/mnt-fn-boot" fnnas-6.18 "$WORK/mnt-fn-root"
fi
sync
cleanup
uloop=;floop=
trap - EXIT
python3 - "$BACKUP" "${built[@]}" <<'PY'
import pathlib,sys,subprocess,json
backup=pathlib.Path(sys.argv[1])
loader=(backup/'gpt_loader_16M.img').read_bytes()
uboot=(backup/'uboot.img').read_bytes()
trust=(backup/'trust.img').read_bytes()
if len(loader)!=16*1024*1024 or loader[64*512:64*512+4]!=b'RKNS':
 raise SystemExit('Expected the original 16 MiB E088 GPT/IDB backup')
if len(uboot)!=4*1024*1024 or not uboot.startswith(b'\xd0\x0d\xfe\xed'):
 raise SystemExit('Expected the original 4 MiB FIT uboot.img; do not use Android boot.img')
if len(trust)!=4*1024*1024 or trust.startswith((b'ANDROID!', b'\xd0\x0d\xfe\xed')):
 raise SystemExit('Expected the original 4 MiB Trust slot backup')
chunks=[(64*512,loader[64*512:16384*512]),(16384*512,uboot),(24576*512,trust)]
for path in sys.argv[2:]:
 parts=json.loads(subprocess.check_output(['sfdisk','-J',path]))['partitiontable']['partitions']
 first=min(p['start'] for p in parts)*512
 assert first>=16*1024*1024
 with open(path,'r+b') as f:
  for offset,data in chunks:
   assert offset+len(data)<=first
   f.seek(offset);f.write(data)
 with open(path,'rb') as f:
  for offset,data in chunks:
   f.seek(offset);assert f.read(len(data))==data
 print(path,'bootloader readback verified')
PY
for image in "${built[@]}"; do
 "$ASSETS/verify_ip105_images.sh" "$image"
 chmod 644 "$image"
done
sha256sum "${built[@]}" > "$OUT/SHA256SUMS.$VERSION"
python3 - "$OUT/build-$VERSION.json" "$DISTRO" "$DATA_UUID" "$STOCK_DTB" "$ASSETS" "$UBUNTU_BASE" "$FN_BASE" "$BACKUP" "${built[@]}" <<'PY'
import sys,json,hashlib,pathlib
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for data in iter(lambda:f.read(1024*1024),b''): h.update(data)
 return h.hexdigest()
inputs=[pathlib.Path(sys.argv[4])]+list(pathlib.Path(sys.argv[5]).glob('*'))
if sys.argv[2]!='fnnas': inputs.append(pathlib.Path(sys.argv[6]))
if sys.argv[2]!='ubuntu': inputs.append(pathlib.Path(sys.argv[7]))
inputs += [pathlib.Path(sys.argv[8])/name for name in ['gpt_loader_16M.img','uboot.img','trust.img']]
config=json.loads((pathlib.Path(sys.argv[5])/'build-config.json').read_text())
if config.get('mali_deb'): inputs.append(pathlib.Path(config['mali_deb']))
manifest={'distro':sys.argv[2],'data_uuid':sys.argv[3],'inputs':{str(p):digest(p) for p in inputs if p.is_file()},'images':sys.argv[9:],'hardware_validation':'Offline integrity checks passed; complete generated image requires on-device boot validation. Equivalent live fixes and limits are documented in docs/FnNAS-0701-hardware-restoration.md.'}
pathlib.Path(sys.argv[1]).write_text(json.dumps(manifest,indent=2)+'\n')
PY
chown -R "${SUDO_USER:-root}:${SUDO_USER:-root}" "$OUT"/dts-*"$VERSION" "$OUT/build-$VERSION.json" "$OUT/SHA256SUMS.$VERSION" "${built[@]}"
echo BUILD_IP105_SUCCESS

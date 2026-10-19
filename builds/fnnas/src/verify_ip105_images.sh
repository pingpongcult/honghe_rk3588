#!/bin/bash
# Verifies without changing the image or filesystem.
set -euo pipefail
IMAGE=${1:?Usage: verify_ip105_images.sh IMAGE}
sgdisk --verify "$IMAGE"
loop=$(losetup --read-only --find --show --partscan "$IMAGE")
work=$(mktemp -d)
cleanup() { mountpoint -q "$work/root" && umount "$work/root" || true; mountpoint -q "$work/boot" && umount "$work/boot" || true; losetup -d "$loop"; rmdir "$work/root" "$work/boot" "$work"; }
mkdir "$work/root" "$work/boot"
trap cleanup EXIT
udevadm settle
if [ "$(blkid -s TYPE -o value "${loop}p2" 2>/dev/null || true)" = btrfs ]; then
 btrfs check --readonly "${loop}p2"
 e2fsck -fn "${loop}p1"
 mount -o ro,nologreplay "${loop}p2" "$work/root"
 mount -o ro,noload "${loop}p1" "$work/boot"
 rootdev="${loop}p2"; boot="$work/boot"
 fnnas=1
else
 e2fsck -fn "${loop}p1"
 mount -o ro,noload "${loop}p1" "$work/root"
 rootdev="${loop}p1"; boot="$work/root/boot"
 fnnas=0
fi
uuid=$(blkid -s UUID -o value "$rootdev")
grep -F "root=UUID=$uuid" "$boot/extlinux/extlinux.conf"
grep -F "UUID=$uuid / " "$work/root/etc/fstab"
dtb="$boot/dtb/rockchip/rk3588-honghe-e088.dtb"
pcie3_status=okay
if [ "$fnnas" = 1 ] && [ "$(fdtget "$dtb" /chosen honghe,pcie3-mode 2>/dev/null || true)" = disabled-for-diagnosis ]; then
 pcie3_status=disabled
fi
for p in /pcie@fe150000 /pcie@fe160000; do [ "$(fdtget "$dtb" "$p" status)" = "$pcie3_status" ]; done
[ "$(fdtget "$dtb" /sata@fe220000 status)" = okay ]
gmac_status=okay
if [ "$fnnas" = 1 ] && [ "$(fdtget "$dtb" /chosen honghe,gmac-mode 2>/dev/null || true)" = disabled-for-diagnosis ]; then
 gmac_status=disabled
fi
[ "$(fdtget "$dtb" /ethernet@fe1b0000 status)" = "$gmac_status" ]
if [ "$(fdtget "$dtb" /serial@feb50000 status)" != okay ]; then
 [ "$fnnas" = 1 ]
 [ "$(fdtget "$dtb" /chosen honghe,console-mode)" = early-only ]
 grep -q 'keep_bootcon' "$boot/extlinux/extlinux.conf"
 grep -q 'clk_ignore_unused' "$boot/extlinux/extlinux.conf"
 ! grep -q 'console=ttyS2' "$boot/extlinux/extlinux.conf"
fi
if [ -s "$boot/Image" ]; then
 [ "$(fdtget "$dtb" /mmc@fe2c0000 status)" = disabled ]
 [ "$(fdtget "$dtb" /i2c@feac0000/lt6911uxc@2b status)" = okay ]
 read -r controller pin active_low < <(fdtget -t u "$dtb" /i2c@feac0000/lt6911uxc@2b reset-gpios)
 [ "$pin" = 9 ] && [ "$active_low" = 1 ]
 bash -n "$work/root/usr/local/sbin/honghe-audio-init"
 if [ -x "$work/root/usr/bin/gst-launch-1.0" ]; then
  test -s "$work/root/usr/lib/aarch64-linux-gnu/gstreamer-1.0/libgstalsa.so"
  test -s "$work/root/usr/lib/aarch64-linux-gnu/gstreamer-1.0/libgstx264.so"
  test -s "$work/root/usr/lib/aarch64-linux-gnu/gstreamer-1.0/libgstlibav.so"
 fi
fi
bash -n "$work/root/usr/local/sbin/honghe-poe-network"
bash -n "$work/root/usr/local/bin/honghe-record"
systemd-analyze --root="$work/root" verify /etc/systemd/system/honghe-poe-network.service
test "$(stat -c %a "$work/root/etc/NetworkManager/system-connections/honghe-poe-bond.nmconnection")" = 600
grep -Fx 'method=auto' "$work/root/etc/NetworkManager/system-connections/honghe-poe-bond.nmconnection"
! grep -q '^address1=' "$work/root/etc/NetworkManager/system-connections/honghe-poe-bond.nmconnection"
bash -n "$work/root/usr/local/sbin/honghe-network-display"
systemd-analyze --root="$work/root" verify /etc/systemd/system/honghe-network-display.service
test -x "$work/root/usr/bin/nmcli"
test -x "$work/root/usr/sbin/NetworkManager"
if [ "$fnnas" = 1 ]; then
 diag_mode=$(fdtget "$dtb" /chosen honghe,initramfs-mode 2>/dev/null || true)
 if [ "$diag_mode" = rescue-shell ] || [ "$diag_mode" = automatic-diagnostics ]; then
  for bootargs_file in "$boot/extlinux/extlinux.conf" "$boot/boot.cmd"; do
   grep -q 'break=top' "$bootargs_file"
   grep -q 'console=ttyS2,1500000' "$bootargs_file"
   ! grep -q 'console=tty1' "$bootargs_file"
   ! grep -q 'panic=' "$bootargs_file"
  done
  [ "$(fdtget "$dtb" /serial@feb50000 status)" = okay ]
 fi
 if [ "$diag_mode" = automatic-diagnostics ]; then
  unmkinitramfs "$boot/initrd.img-6.18.18-trim" "$work/diag-check"
  diag_root="$work/diag-check"
  [ -f "$diag_root/scripts/honghe-autodiag" ] || diag_root="$diag_root/main"
  test -x "$diag_root/scripts/honghe-autodiag"
  sh -n "$diag_root/scripts/honghe-autodiag"
  grep -Fx '/scripts/honghe-autodiag' "$diag_root/init"
  rm -rf "$work/diag-check"
 fi
 kernel=$(sed -n 's/^    kernel \///p' "$boot/extlinux/extlinux.conf")
 test -s "$boot/$kernel"
 file "$boot/$kernel" | grep -F 'Linux kernel ARM64 boot executable Image'
 release=${kernel#vmlinuz-}
 test -d "$work/root/lib/modules/$release"
 grep -Fx 'CONFIG_BTRFS_FS=y' "$boot/config-$release"
 grep -Fx 'CONFIG_SENSORS_PWM_FAN=y' "$boot/config-$release"
 test -s "$work/root/lib/modules/$release/kernel/drivers/net/ethernet/realtek/r8169.ko"
 test -s "$work/root/lib/modules/$release/kernel/drivers/net/bonding/bonding.ko"
 [ "$(fdtget -t u "$dtb" /phy@fee80000 data-lanes)" = '1 1 2 2' ]
 [ "$(fdtget -t u "$dtb" /pwm-fan cooling-levels)" = '0 80 140 200 255' ]
 [ "$(fdtget "$dtb" /i2c@fd880000 status)" = disabled ]
 [ "$(fdtget "$dtb" /i2c@fec80000 status)" = okay ]
 [ "$(fdtget "$dtb" /serial@febc0000 status)" = disabled ]
 [ "$(fdtget "$dtb" /spi@fe2b0000 status)" = disabled ]
 [ "$(fdtget "$dtb" /i2s@fe490000 status)" = disabled ]
 if [ "$(fdtget "$dtb" /chosen honghe,usbdp-phy-mode 2>/dev/null || true)" = disabled-for-diagnosis ]; then
  [ "$(fdtget "$dtb" /chosen honghe,dwc3-mode)" = disabled-for-diagnosis ]
  for path in /phy@fed80000 /phy@fed90000; do
   [ "$(fdtget "$dtb" "$path" status)" = disabled ]
  done
 fi
 if [ "$(fdtget "$dtb" /chosen honghe,dwc3-mode 2>/dev/null || true)" = disabled-for-diagnosis ]; then
  for path in /usb@fc000000 /usb@fc400000; do
   [ "$(fdtget "$dtb" "$path" status)" = disabled ]
  done
 fi
 if [ "$(fdtget "$dtb" /chosen honghe,display-mode 2>/dev/null || true)" = headless ]; then
  for path in /display-subsystem /vop@fdd90000 /hdmi@fde80000 /hdmi@fdea0000; do
   [ "$(fdtget "$dtb" "$path" status)" = disabled ]
  done
 fi
 for reg in regulator@42 regulator@43; do
  fdtget "$dtb" "/i2c@fec80000/$reg" regulator-name
 done
fi
dumpimage -l "$boot/boot.scr"
dumpimage -l "$boot/uInitrd"
echo IMAGE_VERIFY_SUCCESS

#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
    echo "Usage: bash $0 U_BOOT_GIT_CHECKOUT RKBIN_DIRECTORY NEW_OUTPUT_DIRECTORY" >&2
    exit 2
fi

assets=$(cd -- "$(dirname -- "$0")" && pwd)
checkout=$(realpath -- "$1")
rkbin=$(realpath -- "$2")
output=$(realpath -m -- "$3")
revision=5508406582f6f7120dce0c4b3059819a41788db2
export CROSS_COMPILE=${CROSS_COMPILE:-aarch64-linux-gnu-}
export ROCKCHIP_TPL="$rkbin/rk35/rk3588_ddr_lp4_2112MHz_lp5_2736MHz_v1.08.bin"
export BL31="$rkbin/rk35/rk3588_bl31_v1.48.elf"

printf '%s  %s\n' \
    138a2502bcea0cebe581833790060b21d39a67b603d8e7633d8505bd39adea7b "$ROCKCHIP_TPL" \
    ff717807d873ce95e5463ac29e0b5f081f8c5956d57f40376a1a3fe0fb93accf "$BL31" | sha256sum -c -
git -C "$checkout" cat-file -e "$revision^{commit}"
python3 -c 'import elftools'
mkdir -- "$output"
mkdir -- "$output/source"
git -C "$checkout" archive "$revision" | tar -xf - -C "$output/source"
cd "$output/source"
git apply "$assets/e088-bootrom-fit.patch"

make generic-rk3588_defconfig rockchip-ramboot.config
for option in ENV_IS_IN_{MMC,SPI_FLASH,FAT,EXT4,NAND,SATA,UBI,FLASH,EEPROM} \
    CMD_SAVEENV CMD_ENV_SAVE USE_BOOTCOMMAND DISTRO_DEFAULTS BOOTSTD_BOOTCOMMAND \
    EFI_CAPSULE_ON_DISK EFI_CAPSULE_ON_DISK_EARLY BOOTSTD_PROG UPDATE_TFTP; do
    scripts/config --disable "$option"
done
scripts/config --enable ENV_IS_NOWHERE --set-val BOOTDELAY -1 --enable DEBUG_UART_ANNOUNCE --enable USE_PREBOOT
boot_script='echo E088-FNNAS-BOOTROM; setenv devtype mmc; setenv devnum 0; setenv prefix /; if ext4load mmc 0:1 0x0a000000 /boot.scr; then source 0x0a000000; fi; echo E088-BOOT-SCRIPT-RETURNED;'
bootargs='root=/dev/mmcblk0p2 rootfstype=btrfs rw rootwait console=tty1 console=ttyS2,1500000 earlycon=uart8250,mmio32,0xfeb50000 irqchip.gicv3_pseudo_nmi=0 net.ifnames=0 loglevel=6 no_console_suspend panic=0 plymouth.enable=0 rd.plymouth=0'
fallback='if ext4load mmc 0:1 0x02080000 /vmlinuz-6.18.18.c1145-trim; then if ext4load mmc 0:1 0x08300000 /dtb/rockchip/rk3588-honghe-e088.dtb; then if fdt addr 0x08300000; then echo E088-STARTING-FNNAS-KERNEL; booti 0x02080000 - 0x08300000; fi; fi; fi; echo E088-FNNAS-BOOT-RETURNED'
scripts/config --set-str PREBOOT "$boot_script echo E088-FNNAS-RAM-BEGIN; mmc info; setenv bootargs $bootargs; $fallback"
make olddefconfig
grep -Fx CONFIG_ROCKCHIP_MASKROM_IMAGE=y .config
grep -Fx CONFIG_ENV_IS_NOWHERE=y .config
grep -Fx CONFIG_BOOTDELAY=-1 .config
grep -Fx CONFIG_USE_PREBOOT=y .config
if grep -q '^CONFIG_ENV_IS_IN_.*=y$' .config; then
    echo 'Unexpected persistent U-Boot environment' >&2
    exit 1
fi
make -j "${JOBS:-8}"
cmp "$ROCKCHIP_TPL" u-boot-rockchip-usb471.bin
tools/mkimage -n rk3588 -T rksd -d u-boot-rockchip-usb471.bin:u-boot-rockchip-usb472.bin "$output/idbloader.img"
cp u-boot.itb "$output/"
cp .config "$output/u-boot.config"

cd "$output"
python3 - <<'PY'
from pathlib import Path

idb = Path("idbloader.img").read_bytes()
fit = Path("u-boot.itb").read_bytes()
fit_offset = (0x4000 - 0x40) * 512
if not idb.startswith(b"RKNS") or not 0 < len(idb) <= fit_offset or len(idb) % 512:
    raise SystemExit("IDB does not fit the E088 loader slot")
if not fit.startswith(b"\xd0\x0d\xfe\xed") or not 0 < len(fit) <= 0x2000 * 512 or len(fit) % 512:
    raise SystemExit("FIT does not fit the E088 U-Boot slot")
Path("u-boot-rockchip.bin").write_bytes(idb.ljust(fit_offset, b"\xff") + fit)
PY
sha256sum idbloader.img u-boot.itb u-boot-rockchip.bin > SHA256SUMS

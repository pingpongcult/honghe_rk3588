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
else
 e2fsck -fn "${loop}p1"
 mount -o ro,noload "${loop}p1" "$work/root"
 rootdev="${loop}p1"; boot="$work/root/boot"
fi
uuid=$(blkid -s UUID -o value "$rootdev")
grep -F "root=UUID=$uuid" "$boot/extlinux/extlinux.conf"
grep -F "UUID=$uuid / " "$work/root/etc/fstab"
dtb="$boot/dtb/rockchip/rk3588-honghe-e088.dtb"
for p in /pcie@fe150000 /pcie@fe160000 /sata@fe220000 /serial@feb50000; do [ "$(fdtget "$dtb" "$p" status)" = okay ]; done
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
dumpimage -l "$boot/boot.scr"
dumpimage -l "$boot/uInitrd"
echo IMAGE_VERIFY_SUCCESS

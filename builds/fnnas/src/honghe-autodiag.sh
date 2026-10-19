#!/bin/sh
# Initramfs diagnostics: serial output only; disks are inspected read-only.
export PATH=/sbin:/usr/sbin:/bin:/usr/bin
mkdir -p /run/honghe-autodiag /run/honghe-root-ro
tag() { echo "[HONGHE-AUTODIAG] $*"; }
serial_status() {
    tag 'UART counters (ttyS2 is normally line 2)'
    cat /proc/tty/driver/serial 2>/dev/null
}
# Keep a separate process reporting while a driver or udev command waits.
(
    while :; do
        sleep 10
        tag "HEARTBEAT uptime=$(cat /proc/uptime)"
        serial_status
    done
) &
tag 'BEGIN: before udev; no keyboard or serial input required'
cat /proc/cmdline
cat /proc/consoles
ls -l /dev/console /dev/ttyS2
serial_status
cat /proc/modules
ps
step() {
    name=$1; shift
    tag "BEGIN $name"
    logfile="/run/honghe-autodiag/$name.log"
    ( "$@" >"$logfile" 2>&1 ) &
    task=$!
    count=0
    while kill -0 "$task" 2>/dev/null; do
        sleep 1
        count=$((count + 1))
        if [ "$count" -ge 30 ]; then
            tag "WAITING $name after 30 seconds; PID=$task"
            cat "$logfile"
            ps
            cat "/proc/$task/stack" 2>/dev/null
            echo w > /proc/sysrq-trigger 2>/dev/null || true
            # Leave the pending operation alone; do not unload a driver.
            return 124
        fi
    done
    wait "$task"; result=$?
    cat "$logfile"
    tag "END $name status=$result"
    return "$result"
}
idle() {
    tag 'Diagnostics waiting; heartbeats continue. Do not expect a login.'
    while :; do sleep 60; done
}
tag 'ROOT STORAGE INFORMATION'
cat /proc/partitions
cat /proc/filesystems
blkid /dev/mmcblk0p2 2>&1 || true
# Set the partition read-only at the block layer before any mount retry.
# Even a plain ro Btrfs mount can otherwise replay its log to disk.
root_mounted=0
step root-mount mount -t btrfs -o ro,nologreplay /dev/mmcblk0p2 /run/honghe-root-ro
mount_status=$?
if [ "$mount_status" -eq 124 ]; then idle; fi
if [ "$mount_status" -eq 0 ]; then
    root_mounted=1
else
    tag 'ROOT MOUNT FAILED: kernel messages follow'
    dmesg | tail -100
    if command -v blockdev >/dev/null 2>&1 && blockdev --setro /dev/mmcblk0p2 && [ "$(blockdev --getro /dev/mmcblk0p2)" = 1 ]; then
        tag 'Block device read-only confirmed; retrying without nologreplay'
        step root-mount-retry mount -t btrfs -o ro /dev/mmcblk0p2 /run/honghe-root-ro
        retry_status=$?
        if [ "$retry_status" -eq 124 ]; then idle; fi
        if [ "$retry_status" -eq 0 ]; then root_mounted=1; fi
        dmesg | tail -100
    else
        tag 'Read-only block protection unavailable; skipping mount retry'
    fi
fi
if [ "$root_mounted" -eq 1 ]; then
    tag 'ROOT FILESYSTEM READ-ONLY MOUNTED'
    ls -l /run/honghe-root-ro/sbin/init
    cat /run/honghe-root-ro/etc/os-release
    step root-unmount umount /run/honghe-root-ro || idle
else
    tag 'Root mount failed; continuing independent driver diagnostics'
fi
for module in phy_rockchip_usbdp phy_rockchip_samsung_hdptx phy_rockchip_snps_pcie3 display_connector; do
    step "module-$module" modprobe -v "$module" || idle
done
tag 'Starting udev trigger with background heartbeat monitoring'
step udev sh /scripts/init-top/udev
tag 'STATE AFTER UDEV'
cat /proc/modules
ps
echo w > /proc/sysrq-trigger 2>/dev/null || true
idle

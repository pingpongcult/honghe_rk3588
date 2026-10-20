#!/bin/sh
# Diagnostic only: runs independently of udev/network completion, no input needed.
exec </dev/null

# A separate timer must not wait for systemctl, ps, or a busy diagnostic command.
# kmsg also bypasses userspace ownership of the terminal; the console still needs
# working kernel UART output. A missing heartbeat alone cannot prove a hard lock.
if [ -w /dev/kmsg ]; then
    (
        count=0
        while [ "$count" -lt 120 ]; do
            printf '<6>[HONGHE-PULSE] round=%s uptime=%s\n' "$count" "$(cat /proc/uptime)" > /dev/kmsg
            count=$((count + 1))
            sleep 2
        done
    ) &
fi
echo '[HONGHE-BOOT] observer started before coldplug'
round=0
while [ "$round" -lt 24 ]; do
    echo "[HONGHE-BOOT] HEARTBEAT round=$round uptime=$(cat /proc/uptime)"
    timeout -k 1 3 systemctl --no-pager --plain --full list-jobs || echo '[HONGHE-BOOT] list-jobs unavailable or timed out'
    if [ $((round % 3)) -eq 0 ]; then
        echo '[HONGHE-BOOT] TASKS: pid ppid state wait-channel command'
        timeout -k 1 3 ps -e -o pid,ppid,stat,wchan:28,comm || true
        echo '[HONGHE-BOOT] MODULES'
        timeout -k 1 3 cat /proc/modules || true
        if [ -r /sys/kernel/debug/devices_deferred ]; then
            echo '[HONGHE-BOOT] DEFERRED'
            timeout -k 1 3 cat /sys/kernel/debug/devices_deferred || true
        fi
    fi
    round=$((round + 1))
    sleep 10
done
echo '[HONGHE-BOOT] observer finished; normal boot continues'

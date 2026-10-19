#!/bin/bash
# Keep the serial terminal usable; collect driver evidence without user input.
export LC_ALL=C
dmesg -n 1
sleep 20
{
    echo '=== HongHe boot status ==='
    date -Is
    ip -br link
    ip -br address
    ip route
    nmcli device status
    cat /proc/net/bonding/bond0 2>/dev/null || true
    lspci -nnk
    systemctl status honghe-poe-network.service --no-pager -l
    lsusb -t
    dmesg | grep -Ei 'pcie|r816|ethernet|gmac|usb|hub|ttyS2' | tail -100
    echo '=== End HongHe boot status ==='
} > /var/log/honghe-boot-status.log 2>&1
cat /var/log/honghe-boot-status.log > /dev/ttyS2

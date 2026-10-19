#!/bin/bash
# Refresh only when the lease/link changes; do not disrupt the active connection.
set -eu
export LC_ALL=C
mkdir -p /run/honghe
previous=''
while :; do
    address=$(ip -4 -o address show dev bond0 scope global 2>/dev/null | awk '{print $4}' | paste -sd ', ' -)
    carrier=$(cat /sys/class/net/bond0/carrier 2>/dev/null || echo 0)
    if [ -n "$address" ]; then
        message="HongHe IP (DHCP): $address"
    elif [ "$carrier" = 1 ]; then
        message='HongHe IP (DHCP): waiting for a lease from the router'
    else
        message='HongHe IP (DHCP): no Ethernet link; connect either front port'
    fi
    if [ "$message" != "$previous" ]; then
        printf '%s\n' "$message" > /run/honghe/network-banner
        # Both local HDMI console and debug serial show the acquired address.
        for console in /dev/tty1 /dev/ttyS2; do
            [ -c "$console" ] && printf '\n%s\n' "$message" > "$console" || true
        done
        echo "$message"
        previous=$message
    fi
    sleep 5
done

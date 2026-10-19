#!/bin/bash
# Register both measured PCIe NICs with a single persistent active-backup bond.
set -eu
exec > >(tee -a /var/log/honghe-network.log) 2>&1
echo "HongHe POE network setup: $(date -Is)"
for driver in r8168 r8169; do modprobe "$driver" 2>/dev/null || true; done
modprobe bonding
udevadm settle --timeout=30 || true
# NM's D-Bus name can appear before its Settings object is exported.
# Wait for the operation we actually need, rather than only service startup.
ready=0
for attempt in $(seq 1 60); do
    if nmcli --wait 3 connection reload; then
        ready=1
        break
    fi
    echo "Waiting for NetworkManager Settings ($attempt/60)"
    sleep 1
done
if [ "$ready" -ne 1 ]; then
    echo 'NetworkManager Settings did not become ready.'
    exit 1
fi
found=0
for attempt in $(seq 1 30); do
    found=0
    for dev in /sys/class/net/*; do
        [ -e "$dev/device/driver" ] || continue
        driver=$(basename "$(readlink -f "$dev/device/driver")")
        case "$driver" in r8168|r8169) ;; *) continue ;; esac
        iface=$(basename "$dev")
        profile="honghe-poe-$iface"
        if ! nmcli -g connection.id connection show "$profile" >/dev/null 2>&1; then
            nmcli connection add type ethernet con-name "$profile" ifname "$iface" master honghe-poe-bond slave-type bond
            nmcli connection modify "$profile" connection.autoconnect yes
        fi
        # Activating a port also activates its master. Do not reactivate the
        # master or an already connected port, which interrupts live traffic.
        active_profile=$(nmcli -g GENERAL.CONNECTION device show "$iface" 2>/dev/null || true)
        if [ "$active_profile" != "$profile" ]; then
            nmcli --wait 20 connection up "$profile" || true
        fi
        found=$((found+1))
    done
    [ "$found" -ge 1 ] && break
    sleep 1
done
for attempt in $(seq 1 10); do
    slaves=$(cat /sys/class/net/bond0/bonding/slaves 2>/dev/null || true)
    [ -n "$slaves" ] && break
    sleep 1
done
ip -br address
ip route
cat /proc/net/bonding/bond0 2>/dev/null || true
dmesg | grep -Ei 'pcie|r816|ethernet|gmac|phy' | tail -80 || true
if [ "$found" -eq 0 ]; then
    echo "No RTL8111 PCIe NIC registered. Examine kernel PCIe/PHY probe logs."
    exit 1
fi
if [ "$found" -lt 2 ]; then
    echo "Only $found RTL8111 NIC is available; continue using the detected port."
fi
slaves=$(cat /sys/class/net/bond0/bonding/slaves 2>/dev/null || true)
if [ -z "$slaves" ]; then
    echo 'POE bond activation failed or has no member interfaces.'
    exit 1
fi
for attempt in $(seq 1 60); do
    if ip -4 -o address show dev bond0 scope global | grep -q ' inet '; then
        echo 'DHCP address acquired:'
        ip -4 -br address show dev bond0
        exit 0
    fi
    sleep 1
done
echo 'Bond is configured; DHCP lease is pending. NetworkManager continues retrying.'

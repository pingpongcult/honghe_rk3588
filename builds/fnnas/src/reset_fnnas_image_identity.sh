#!/usr/bin/env bash
set -euo pipefail

root=$(realpath -e -- "${1:?mounted FnNAS image root required}")
source=$(findmnt -n -o SOURCE --mountpoint "$root")
if [[ ! $source =~ ^/dev/loop[0-9]+(p[0-9]+)?(\[.*\])?$ ]]; then
    echo "Expected a mounted loop-device image root, got $source" >&2
    exit 1
fi

for directory in etc etc/ssh etc/systemd/system var/lib/dbus; do
    if [[ $(realpath -m -- "$root/$directory") != "$root/$directory" ]]; then
        echo "Unexpected symlink in image directory $directory" >&2
        exit 1
    fi
done

if [[ -L $root/etc/machine-id ]]; then
    echo 'Refusing to follow a machine-id symlink' >&2
    exit 1
fi
: > "$root/etc/machine-id"
if [[ -d $root/var/lib/dbus ]]; then
    ln -sfn /etc/machine-id "$root/var/lib/dbus/machine-id"
fi

if [[ -d $root/etc/ssh && -x $root/usr/bin/ssh-keygen ]]; then
    find "$root/etc/ssh" -maxdepth 1 -type f -name 'ssh_host_*_key*' -delete
    install -d -m 755 "$root/etc/systemd/system/ssh.service.d"
    cat > "$root/etc/systemd/system/honghe-ssh-host-keys.service" <<'UNIT'
[Unit]
Description=Generate this device's SSH host keys

[Service]
Type=oneshot
ExecStart=/usr/bin/ssh-keygen -A
RemainAfterExit=yes
UNIT
    cat > "$root/etc/systemd/system/ssh.service.d/10-honghe-host-keys.conf" <<'UNIT'
[Unit]
Requires=honghe-ssh-host-keys.service
After=honghe-ssh-host-keys.service
UNIT
fi

printf 'Reset cloned FnNAS machine ID and SSH host keys in %s\n' "$root"

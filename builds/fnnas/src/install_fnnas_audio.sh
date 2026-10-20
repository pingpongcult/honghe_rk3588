#!/bin/bash
# Install Debian-managed ALSA tools in the target root, then its board initializer.
set -euo pipefail
root=$(readlink -f "${1:?target root}")
assets=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
test "$root" != /
test -s "$root/etc/debian_version"
test ! -e "$root/etc/resolv.conf.honghe-audio-save"
test ! -L "$root/etc/resolv.conf.honghe-audio-save"
test ! -e "$root/usr/sbin/policy-rc.d.honghe-audio-save"
restore_dns=0
restore_policy=0
cleanup() {
    mountpoint -q "$root/proc" && umount "$root/proc" || true
    mountpoint -q "$root/dev" && umount "$root/dev" || true
    rm -f "$root/etc/resolv.conf" "$root/usr/sbin/policy-rc.d"
    if [ "$restore_dns" = 1 ]; then mv "$root/etc/resolv.conf.honghe-audio-save" "$root/etc/resolv.conf"; fi
    if [ "$restore_policy" = 1 ]; then mv "$root/usr/sbin/policy-rc.d.honghe-audio-save" "$root/usr/sbin/policy-rc.d"; fi
}
if [ -e "$root/etc/resolv.conf" ] || [ -L "$root/etc/resolv.conf" ]; then
    mv "$root/etc/resolv.conf" "$root/etc/resolv.conf.honghe-audio-save"
    restore_dns=1
fi
if [ -e "$root/usr/sbin/policy-rc.d" ] || [ -L "$root/usr/sbin/policy-rc.d" ]; then
    mv "$root/usr/sbin/policy-rc.d" "$root/usr/sbin/policy-rc.d.honghe-audio-save"
    restore_policy=1
fi
trap cleanup EXIT
cp /etc/resolv.conf "$root/etc/resolv.conf"
printf '#!/bin/sh\nexit 101\n' > "$root/usr/sbin/policy-rc.d"
chmod 755 "$root/usr/sbin/policy-rc.d"
mount --bind /dev "$root/dev"
mount -t proc proc "$root/proc"
# FnNAS keeps /var/log on a volatile path absent in an offline root. Resolve
# that path inside the chroot, rather than following its absolute host symlink.
chroot "$root" /bin/mkdir -p /var/log/apt
chroot "$root" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get \
    -o Acquire::Retries=2 -o Acquire::http::Timeout=20 -o Dpkg::Use-Pty=0 \
    -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold \
    install -y --no-install-recommends alsa-utils
chroot "$root" apt-get clean
install -D -m 755 "$assets/honghe-audio-init.sh" "$root/usr/local/sbin/honghe-audio-init"
install -D -m 644 "$assets/honghe-audio-init.service" "$root/etc/systemd/system/honghe-audio-init.service"
mkdir -p "$root/etc/systemd/system/multi-user.target.wants"
ln -sfn ../honghe-audio-init.service "$root/etc/systemd/system/multi-user.target.wants/honghe-audio-init.service"
echo HONGHE_AUDIO_TOOLS_INSTALLED

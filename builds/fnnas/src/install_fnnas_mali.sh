#!/bin/bash
# Install the tested ARM runtime privately; never execute package maintainer scripts.
set -euo pipefail
root=$(readlink -f "${1:?target root directory}")
package=${2:?libmali deb}
expected=${3:?expected SHA256}
assets=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
test -d "$root/etc"
[[ "$expected" =~ ^[0-9a-f]{64}$ ]]
test "$(sha256sum "$package" | cut -d' ' -f1)" = "$expected"
test "$(dpkg-deb -f "$package" Architecture)" = arm64
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
dpkg-deb -x "$package" "$work"
library="$work/usr/lib/aarch64-linux-gnu/libmali-x11/libmali-valhall-g610-g13p0-x11-wayland-gbm.so"
test -s "$library"
test -e "$root/usr/lib/aarch64-linux-gnu/libOpenCL.so.1"
install -D -m 644 "$library" "$root/opt/honghe/libmali/libmali.so.1"
for name in libEGL.so.1 libGLESv2.so.2 libGLESv1_CM.so.1 libgbm.so.1; do
    ln -sfn libmali.so.1 "$root/opt/honghe/libmali/$name"
done
install -D -m 644 "$work/usr/share/doc/libmali-g610-x11/copyright" \
    "$root/opt/honghe/libmali/share/copyright"
mkdir -p "$root/etc/OpenCL/vendors" "$root/etc/honghe"
printf '/opt/honghe/libmali/libmali.so.1\n' > "$root/etc/OpenCL/vendors/honghe-mali.icd"
install -D -m 755 "$assets/honghe-gpu-check.py" "$root/usr/local/bin/honghe-gpu-check"
install -D -m 755 "$assets/honghe-mali.sh" "$root/usr/local/bin/honghe-mali"
python3 - "$root/etc/honghe/mali-runtime.json" "$expected" <<'PY'
import json,sys
from pathlib import Path
Path(sys.argv[1]).write_text(json.dumps({
    'package': 'libmali-g610-x11_1.0.5-2_arm64.deb',
    'sha256': sys.argv[2], 'userspace_ddk': 'g13p0-01eac0',
    'source': 'https://ppa.launchpadcontent.net/jjriek/panfork-mesa/ubuntu/pool/main/libm/libmali-dri2to3/libmali-g610-x11_1.0.5-2_arm64.deb',
    'layout': 'private /opt/honghe/libmali; OpenCL ICD; explicit GLES wrapper',
    'vulkan': 'Not supplied by this library; do not register a Vulkan ICD',
}, indent=2)+'\n')
PY
echo MALI_RUNTIME_INSTALLED

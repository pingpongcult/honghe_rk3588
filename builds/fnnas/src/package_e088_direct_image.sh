#!/usr/bin/env bash
# Package an E088-adapted root/BOOT image for the tested Samsung eMMC geometry.
set -euo pipefail

if [[ $# != 3 ]]; then
    echo "Usage: bash $0 ADAPTED.img VERIFIED_E088_BOOT_REGION.bin NEW_OUTPUT.img" >&2
    exit 2
fi

export LC_ALL=C
assets=$(cd -- "$(dirname -- "$0")" && pwd)
base=$1
boot_region=$2
output=$3
working="$output.partial.img"
sector_size=512
sectors=30535680
write_start=64
write_end=24576
[[ $output == *.img && ! -e $output && ! -e $working ]]
test "$(stat -c %s "$boot_region")" = "$(( (write_end - write_start) * sector_size ))"
printf '%s  %s\n' 9ea1f07b0fe00c57f6a1398367837806a5f816b70d23784c3fa66777cd2db4e9 "$boot_region" | sha256sum -c -

base_gpt=$(python3 "$assets/verify_gpt.py" "$base")
python3 - "$base_gpt" <<'PY'
import json
import sys
report = json.loads(sys.argv[1])
boot, root = report["partitions"]
if (boot["start_lba"], boot["end_lba"], root["start_lba"]) != (65536, 843775, 876544):
    raise SystemExit("Unexpected E088 BOOT/rootfs layout")
PY

old_first_backup_sector=$(python3 - "$base" <<'PY'
import struct
import sys
with open(sys.argv[1], "rb") as image:
    image.seek(512 + 48)
    print(struct.unpack("<Q", image.read(8))[0] + 1)
PY
)
old_size=$(stat -c %s "$base")
old_sectors=$(( old_size / sector_size ))
(( old_first_backup_sector > write_end && old_first_backup_sector < old_sectors && old_sectors < sectors ))

cp --reflink=auto --sparse=always -- "$base" "$working"
truncate -s "$(( sectors * sector_size ))" -- "$working"
sgdisk -e "$working"
dd if=/dev/zero of="$working" bs="$sector_size" seek="$old_first_backup_sector" \
    count="$(( old_sectors - old_first_backup_sector ))" conv=notrunc status=none
dd if="$boot_region" of="$working" bs="$sector_size" seek="$write_start" conv=notrunc status=none
cmp -i "0:$(( write_start * sector_size ))" "$boot_region" "$working" -n "$(stat -c %s "$boot_region")"
from=$(( write_end * sector_size ))
end=$(( old_first_backup_sector * sector_size ))
cmp -i "$from:$from" -n "$(( end - from ))" "$base" "$working"

new_gpt=$(python3 "$assets/verify_gpt.py" "$working")
python3 - "$base_gpt" "$new_gpt" <<'PY'
import json
import sys
before, after = map(json.loads, sys.argv[1:])
if before["partitions"] != after["partitions"]:
    raise SystemExit("Packaging changed a partition range or GUID")
PY
mv -T --no-clobber -- "$working" "$output"
test ! -e "$working"
printf 'Verified full E088 raw image: %s\n' "$output"

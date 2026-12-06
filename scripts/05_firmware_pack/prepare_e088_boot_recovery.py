"""Prepare or verify an E088 boot-region repair using regular dump files."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import uuid
import zlib


SECTOR_SIZE = 512
START = 0x40 * SECTOR_SIZE
FIT_OFFSET = 0x4000 * SECTOR_SIZE
END = 0x6000 * SECTOR_SIZE
BOOT_START = 0x10000
BOOT_END = 0xCE000
SNAPSHOT_SIZE = BOOT_END * SECTOR_SIZE
REPLACEMENT = "e088-write-lba-00000040.bin"
ROLLBACK = "e088-rollback-lba-00000040.bin"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_snapshot(path):
    if not path.is_file() or path.stat().st_size != SNAPSHOT_SIZE:
        raise ValueError(f"expected a regular LBA 0 through 0x{BOOT_END - 1:x} dump")
    with path.open("rb") as stream:
        head = stream.read(BOOT_START * SECTOR_SIZE)
        boot_hash = hashlib.file_digest(stream, "sha256").hexdigest()

    header = head[SECTOR_SIZE:2 * SECTOR_SIZE]
    if header[:8] != b"EFI PART":
        raise ValueError("primary GPT header missing")
    length, checksum = struct.unpack_from("<II", header, 12)
    if not 92 <= length <= SECTOR_SIZE:
        raise ValueError("invalid GPT header size")
    if zlib.crc32(header[:16] + bytes(4) + header[20:length]) != checksum:
        raise ValueError("invalid GPT header checksum")
    current, backup, first_usable, last_usable = struct.unpack_from("<4Q", header, 24)
    if not (current == 1 and 1 < first_usable <= BOOT_START < last_usable < backup):
        raise ValueError("invalid GPT usable range")
    table_lba, count, entry_size, checksum = struct.unpack_from("<QIII", header, 72)
    table_start = table_lba * SECTOR_SIZE
    table_end = table_start + count * entry_size
    if not (table_lba >= 2 and count and entry_size >= 128 and table_end <= START):
        raise ValueError("primary GPT partition array overlaps the write region")
    table = head[table_start:table_end]
    if zlib.crc32(table) != checksum:
        raise ValueError("invalid GPT partition array checksum")

    partitions = []
    for offset in range(0, len(table), entry_size):
        entry = table[offset:offset + entry_size]
        if entry[:16] != bytes(16):
            kind = str(uuid.UUID(bytes_le=entry[:16]))
            name = entry[56:128].decode("utf-16-le").rstrip("\0")
            start, end = struct.unpack_from("<QQ", entry, 32)
            if not first_usable <= start <= end <= last_usable:
                raise ValueError("partition outside the GPT usable range")
            partitions.append((kind, name, start, end))
    if len(partitions) != 2 or partitions[0] != (
        "bc13c2ff-59e6-4262-a352-b275fd6f7172", "BOOT", BOOT_START, BOOT_END - 1
    ):
        raise ValueError(f"expected the E088 v13 r2 partition layout, found {partitions}")
    kind, name, start, _ = partitions[1]
    if kind != "0fc63daf-8483-4772-8e79-3d69d8477de4" or name not in ("rootfs", "") or start != 0xD6000:
        raise ValueError(f"expected the E088 v13 r2 root partition, found {partitions[1]}")

    return head[START:END], {
        "before_write_region_sha256": digest(head[:START]),
        "after_write_region_to_boot_sha256": digest(head[END:]),
        "boot_partition_sha256": boot_hash,
    }


def prepare(snapshot, combined, idb, fit, output):
    original, preserved = load_snapshot(snapshot)
    image, loader, uboot = (path.read_bytes() for path in (combined, idb, fit))
    fit_offset = FIT_OFFSET - START
    if not (loader.startswith(b"RKNS") and 0 < len(loader) <= fit_offset):
        raise ValueError("expected an RK3588 RKNS IDB loader")
    if not (uboot.startswith(b"\xd0\x0d\xfe\xed") and 8 <= len(uboot) <= END - FIT_OFFSET):
        raise ValueError("expected a FIT within the U-Boot slot")
    fit_size = int.from_bytes(uboot[4:8], "big")
    if not 40 <= fit_size <= len(uboot):
        raise ValueError("invalid FIT header size")
    if len(image) % SECTOR_SIZE or image != loader.ljust(fit_offset, b"\xff") + uboot:
        raise ValueError("combined image must match the IDB, FF padding, and FIT at their expected offsets")
    replacement = image.ljust(END - START, b"\xff")
    output.mkdir()
    (output / REPLACEMENT).write_bytes(replacement)
    (output / ROLLBACK).write_bytes(original)
    manifest = {
        "board": "Honghe E088",
        "system": "FnNAS v13 r2, Linux 6.18.18.c1145-trim",
        "sector_size": SECTOR_SIZE,
        "write_start_lba": START // SECTOR_SIZE,
        "write_sector_count": (END - START) // SECTOR_SIZE,
        "snapshot_sector_count": BOOT_END,
        "preserved": preserved,
        "files": {REPLACEMENT: digest(replacement), ROLLBACK: digest(original)},
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared {output} for LBA 0x{START // SECTOR_SIZE:x} through 0x{END // SECTOR_SIZE - 1:x}")


def check(snapshot, package, state):
    installed, preserved = load_snapshot(snapshot)
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    if manifest["preserved"] != preserved:
        raise ValueError("GPT, reserved region, Trust, or BOOT differs from the reference dump")
    for name in (REPLACEMENT, ROLLBACK):
        data = (package / name).read_bytes()
        if len(data) != END - START or digest(data) != manifest["files"][name]:
            raise ValueError(f"invalid size or SHA-256 for {name}")
    expected = REPLACEMENT if state == "replacement" else ROLLBACK
    if digest(installed) != manifest["files"][expected]:
        raise ValueError(f"installed boot region does not match {state}")
    print(f"Verified {state} and all preserved sectors through BOOT")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("prepare")
    for argument in ("snapshot", "combined", "idb", "fit", "output"):
        build.add_argument(argument, type=Path)
    verify = commands.add_parser("check")
    verify.add_argument("snapshot", type=Path)
    verify.add_argument("package", type=Path)
    verify.add_argument("state", choices=("replacement", "original"))
    args = vars(parser.parse_args())
    command = args.pop("command")
    try:
        (prepare if command == "prepare" else check)(**args)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()

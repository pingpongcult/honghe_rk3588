"""Read-only validation of both GPT copies in a completed image file."""
import argparse
import json
from pathlib import Path
import struct
import uuid
import zlib


def verify(path):
    path = Path(path)
    assert path.is_file() and path.suffix == '.img'
    size = path.stat().st_size
    assert size % 512 == 0
    last = size // 512 - 1
    with path.open('rb') as stream:
        def header(lba, other):
            stream.seek(lba * 512); block = stream.read(512)
            assert block[:8] == b'EFI PART'
            length, expected_crc = struct.unpack_from('<II', block, 12)
            assert 92 <= length <= 512
            content = bytearray(block[:length]); content[16:20] = bytes(4)
            assert zlib.crc32(content) == expected_crc
            current, backup, first_usable, last_usable = struct.unpack_from('<4Q', block, 24)
            assert current == lba and backup == other
            table, count, entry_size, entries_crc = struct.unpack_from('<QIII', block, 72)
            assert 128 <= entry_size <= 4096 and count * entry_size <= 1024**2
            assert table * 512 + count * entry_size <= size
            stream.seek(table * 512); entries = stream.read(count * entry_size)
            assert zlib.crc32(entries) == entries_crc
            partitions = []
            for pos in range(0, len(entries), entry_size):
                entry = entries[pos:pos + entry_size]
                if entry[:16] == bytes(16): continue
                start, end = struct.unpack_from('<QQ', entry, 32)
                assert first_usable <= start <= end <= last_usable
                partitions.append({'start_lba': start, 'end_lba': end,
                                   'uuid': str(uuid.UUID(bytes_le=entry[16:32]))})
            return entries, partitions
        primary, partitions = header(1, last)
        secondary, other = header(last, 1)
        assert primary == secondary and partitions == other
        assert len(partitions) == 2 and partitions[0]['start_lba'] >= 32768
        assert partitions[0]['end_lba'] < partitions[1]['start_lba']
    return {'image': str(path.resolve()), 'size': size, 'primary_gpt_crc_valid': True,
            'secondary_gpt_crc_valid': True, 'tables_identical': True, 'partitions': partitions}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('image')
    parser.add_argument('--report')
    args = parser.parse_args()
    result = verify(args.image)
    text = json.dumps(result, indent=2)
    if args.report: Path(args.report).write_text(text, encoding='utf-8')
    print(text)

"""Create a SHA-256 guarded delta for equal-size build images.

The original and new images remain untouched. Apply to a copy of the original
with apply_image_delta.py; it verifies both the starting and final hashes.
"""
import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path


def main():
    old, new, delta = map(Path, sys.argv[1:])
    size = old.stat().st_size
    if size != new.stat().st_size:
        raise ValueError('Images must have equal sizes')
    if delta.exists() or delta.resolve() in [old.resolve(), new.resolve()]:
        raise ValueError('Delta output must be a new file')
    def digest(path):
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    metadata = dict(size=size, old_sha256=digest(old), new_sha256=digest(new))
    encoded = json.dumps(metadata).encode()
    changed = 0
    with old.open('rb') as a, new.open('rb') as b, gzip.open(delta, 'wb', compresslevel=1) as out:
        out.write(struct.pack('>I', len(encoded))); out.write(encoded)
        offset = 0
        while before := a.read(4096):
            after = b.read(len(before))
            if before != after:
                out.write(struct.pack('>QI', offset, len(after))); out.write(after)
                changed += len(after)
            offset += len(before)
    print(json.dumps(dict(**metadata, changed_bytes=changed, delta_bytes=delta.stat().st_size)))


if __name__ == '__main__':
    main()

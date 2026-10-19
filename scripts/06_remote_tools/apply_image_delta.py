"""Apply an integrity-checked image delta produced on the build host."""
import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path

image,patch=map(Path,sys.argv[1:])
with gzip.open(patch,'rb') as stream:
    size=struct.unpack('>I',stream.read(4))[0]
    meta=json.loads(stream.read(size))
    assert image.stat().st_size==meta['size']
    with image.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==meta['old_sha256']
    count=0
    with image.open('r+b') as out:
        while header:=stream.read(12):
            assert len(header)==12
            offset,length=struct.unpack('>QI',header)
            assert offset+length<=meta['size']
            data=stream.read(length);assert len(data)==length
            out.seek(offset);out.write(data);count+=1
    with image.open('rb') as f: actual=hashlib.file_digest(f,'sha256').hexdigest()
    assert actual==meta['new_sha256'],(actual,meta['new_sha256'])
    print(image.name,'delta applied:',count,'blocks, SHA256',actual)

"""Assemble a signed, self-contained snapshot for main/updates/."""
import argparse
import os
import re
import struct
import subprocess
import tempfile
from pathlib import Path
import repo713 as repo

def assemble(src, names=None):
    names = names or {}
    catalog = (src/'index.bin').read_bytes()
    serial, rows = repo.parse(catalog)
    repo.require('system' in rows and set(names) <= rows.keys(), 'invalid release or package override')
    header = b'N141' + struct.pack('>I', len(catalog)) + catalog
    items = {}
    for name, (_, size, digest) in rows.items():
        leaf = names.get(name, f'Null-{name}-{serial}.bundle')
        repo.require(len(leaf)<=48 and re.fullmatch(r'Null-[a-zA-Z0-9_.-]+\.bundle',leaf)
                     and leaf not in items, 'bad or duplicate bundle name')
        data = bytearray((src/(name+'.bin')).read_bytes())
        repo.require(len(data)==size and repo.sha(data)==digest, 'manifest or ISO changed')
        chunks = list(src.glob(name+'.*.blk'))
        for i in range(len(chunks)):
            block = (src/f'{name}.{i}.blk').read_bytes()
            repo.require(1<=len(block)<=32737, 'invalid block')
            data += struct.pack('>I',len(block)) + block
        repo.require(len(data) <= (24*1024*1024-1536 if name=='system' else 9*1024*1024),
                     'bundle exceeds kernel limit')
        items[leaf] = data
        header += struct.pack('>49sI32sB',leaf.encode(),len(data),repo.sha(data),
                              int(data.startswith(b'NPKG\0\0\0\2')))
    sig = subprocess.check_output(['openssl','dgst','-sha256','-sign',repo.KEY],input=header)
    repo.require(len(sig)==256 and pow(int.from_bytes(sig,'big'),65537,repo.MODULUS).to_bytes(256,'big')
                 == b'\0\1'+b'\xff'*202+b'\0'+bytes.fromhex('3031300d060960864801650304020105000420')+repo.sha(header),
                 'signing key mismatch')
    index = header + sig
    return {**{k:index+v for k,v in items.items()}, 'index':index}

def write_feed(src,dest,names):
    files = assemble(src,names)
    repo.require(not dest.is_symlink(), 'unexpected link')
    dest.mkdir(exist_ok=True)
    for leaf,data in files.items():
        f = dest/leaf
        repo.require(not f.is_symlink() and (leaf=='index' or not f.exists() or f.read_bytes()==data),
                     'use a unique filename per release: '+leaf)
    old = dest/'index'
    if old.exists() and old.read_bytes()!=files['index']:
        prev = old.read_bytes()
        repo.require(prev[:4]==b'N141' and prev[12:16]<files['index'][12:16], 'refusing older/conflicting index')
    for leaf,data in files.items():  # index last
        with tempfile.NamedTemporaryFile(dir=dest,delete=False) as f:
            f.write(data)
        os.replace(f.name,dest/leaf)
        print('[ FEED ]',dest/leaf,len(data))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path)
    cli.add_argument('--name',action='append',default=[],metavar='PACKAGE=Null-custom.bundle')
    a=cli.parse_args()
    write_feed(a.source,Path('updates'),dict(x.split('=',1) for x in a.name))

#!/usr/bin/env python3
"""Select regular files from a Debian or Arch archive. Never install to the host."""
import argparse,io,re,subprocess,tarfile,tempfile
from pathlib import Path
import npkg
from npkg import need
CAP=64*1024*1024
EXT=('', '.gz','.xz','.bz2','.zst')

def deb(raw):
    need(raw.startswith(b'!<arch>\n'),'not Debian ar')
    pos=8;seen={};kind=None
    while pos<len(raw):
        h=raw[pos:pos+60];pos+=60
        need(len(h)==60 and h[58:]==b'`\n' and h[48:58].strip().isdigit(),'bad ar header')
        name=h[:16].decode('ascii').rstrip().removesuffix('/')
        n=int(h[48:58])
        need(pos+n<=len(raw) and name not in seen and len(seen)<32,'invalid ar member')
        seen[name]=raw[pos:pos+n];pos+=n
        if n&1:
            need(raw[pos:pos+1]==b'\n','bad ar padding');pos+=1
        if name.startswith('data.tar'):
            need(kind is None and name[8:] in EXT,'duplicate/unknown data tar')
            kind=name
    need(seen.get('debian-binary')==b'2.0\n' and kind and
         sum('control.tar'+x in seen for x in EXT)==1,'missing Debian metadata')
    return seen[kind],kind[8:]

def expand(payload,ext):
    if not ext: return payload
    cmd={'.gz':['gzip','-dc'],'.xz':['xz','-dc','--memlimit-decompress=96MiB'],
         '.bz2':['bzip2','-dc'],'.zst':['zstd','-qdc','-M96MB']}[ext]
    with tempfile.TemporaryFile() as stream:
        stream.write(payload);stream.seek(0)
        with subprocess.Popen(cmd,stdin=stream,stdout=subprocess.PIPE) as p:
            data=p.stdout.read(2*CAP+1)
            if len(data)>2*CAP:
                p.kill();raise ValueError('expanded archive exceeds 128 MiB')
            need(p.wait()==0,'decompression failed')
            return data

def clean(path):
    while path.startswith('./'): path=path[2:]
    need(0<len(path)<=512 and '\\' not in path and
         all(ord(x)>=32 for x in path) and not any(
             x in ('','.','..') for x in path.split('/')),'invalid member path')
    return path

def select(src,members):
    wanted={clean(x) for x in members}
    need(len(wanted)==len(members) and 1<=len(wanted)<=16,'choose 1..16 distinct files')
    raw=npkg.read2(src,CAP)
    arch=any(src.name.endswith('.pkg.tar'+x) for x in EXT)
    if arch:
        payload,ext=raw,src.name.rsplit('.pkg.tar',1)[1]
    elif src.suffix=='.deb': payload,ext=deb(raw)
    else:
        need(any(src.name.endswith('.tar'+x) for x in EXT),'expected a Debian or tar package')
        payload,ext=raw,src.name.rsplit('.tar',1)[1]
    files={};seen=set();total=0;metadata=False
    with tarfile.open(fileobj=io.BytesIO(expand(payload,ext)),mode='r:') as tar:
        for index,entry in enumerate(tar):
            need(index<32768 and entry.size>=0,'invalid archive size')
            if entry.isdir() and entry.name in ('.','./'): continue
            path=clean(entry.name)
            need(path not in seen,'duplicate member: '+path)
            seen.add(path)
            regular=entry.type in (tarfile.REGTYPE,tarfile.AREGTYPE) and entry.sparse is None
            if arch and path=='.PKGINFO':
                metadata=regular and entry.size>0
            if path not in wanted: continue
            leaf=path.split('/')[-1];total+=entry.size
            need(regular and npkg.valid(leaf,False) and leaf not in files,'not a unique regular file: '+path)
            need(total<=npkg.MAXDATA,'selected data exceeds 8 MiB')
            with tar.extractfile(entry) as stream:
                data=stream.read(entry.size+1)
            need(len(data)==entry.size,'truncated data')
            files[leaf]=data
    need(not arch or metadata,'missing .PKGINFO')
    need(len(files)==len(wanted),'missing requested file')
    return files

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--name',required=True);p.add_argument('--revision',type=int,required=True)
    p.add_argument('--member',action='append',required=True)
    p.add_argument('--requires',action='append',default=[],metavar='PACKAGE:MIN')
    a=p.parse_args();deps={}
    for spec in a.requires:
        key,rev=spec.split(':')
        need(key not in deps,'duplicate requirement');deps[key]=int(rev)
    files=select(a.source,a.member)
    blob=npkg.pack2(a.name,a.revision,files,deps)
    npkg.unpack2(blob)
    with a.output.open('xb') as out: out.write(blob)
    print('Imported',a.source.name,'->',a.output.name,', '.join(files))

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,tarfile.TarError,EOFError) as e:raise SystemExit('Import failed: '+str(e))

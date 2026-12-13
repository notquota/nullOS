#!/usr/bin/env python3
"""NPKG2, flat data packages. V1 import retained. Example:
  python3 tools/npkg.py build docs 2 files docs.npkg --requires fonts:1
  python3 tools/npkg.py inspect docs.npkg
  python3 tools/npkg.py bundle 6 build-85/NullOS-8.5.iso fonts.npkg docs.npkg
  python3 tools/npkg.py demo 4 build-85/NullOS-8.5.iso
Use a higher catalog sequence each time. Never publish a new payload at
an old package revision. Run only a helper built by a trusted developer.
"""
import argparse, base64, hashlib, re, struct, subprocess, sys
from pathlib import Path
sys.dont_write_bytecode=True
import repo713 as repo

HEADER=struct.Struct(">4sI24sII")
ENTRY=struct.Struct(">48sI32s")
LIMIT=262144

def need(test,msg):
    if not test: raise ValueError(msg)

def valid(name,package):
    if package: return repo.name_ok(name) and name!="system"
    return bool(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.-]{0,46}",name))

def field(raw,package):
    name=raw.rstrip(b"\0").decode("ascii")
    need(valid(name,package),"unsafe name")
    return name

def parse(data):
    need(HEADER.size<=len(data)<=LIMIT,"bad package length")
    magic,v,raw,rev,num=HEADER.unpack_from(data)
    need(magic==b"NPKG" and v==1 and rev and 1<=num<=16,"bad package header")
    name=field(raw,True)
    pos=HEADER.size
    files={}
    for _ in range(num):
        need(len(data)-pos>=ENTRY.size,"short entry")
        key,n,digest=ENTRY.unpack_from(data,pos)
        pos+=ENTRY.size
        key=field(key,False)
        need(key not in files and n<=len(data)-pos,"duplicate file or invalid length")
        files[key]=data[pos:pos+n]
        need(repo.sha(files[key])==digest,"checksum mismatch: "+key)
        pos+=n
    need(pos==len(data),"trailing bytes")
    return name,rev,files

def build(name,revision,files):
    need(valid(name,True) and 0<revision<2**32,"bad name or revision")
    need(1<=len(files)<=16,"expected 1 to 16 files")
    data=bytearray(HEADER.pack(b"NPKG",1,name.encode(),revision,len(files)))
    for key,item in sorted(files.items()):
        need(valid(key,False),"unsupported filename: "+key)
        need(len(data)+ENTRY.size+len(item)<=LIMIT,"package exceeds 256 KiB")
        data+=ENTRY.pack(key.encode(),len(item),repo.sha(item))+item
    return bytes(data)

def source(f):
    need(not f.is_symlink() and f.is_file() and f.stat().st_size<=LIMIT,"invalid input: "+str(f))
    with f.open("rb") as reader: data=reader.read(LIMIT+1)
    need(len(data)<=LIMIT,"file too large")
    return data

# NPKG2: v1 header with format 2, be32 dependency count, (name,min rev)
# rows, then per-file (name, size, SHA-256 for each 32736 byte group).
# Packed groups follow in file order. Each has a be16 length + codec + data.
GROUP=4092*8
MAXDATA=8*1024*1024
DEP=struct.Struct(">24sI")
FILE=struct.Struct(">48sI")

def compress(raw):
    # PackBits variant. 0..127 = literal, 128..255 = repeat, low seven bits + 1.
    out=bytearray()
    literal=bytearray()
    def flush():
        if literal:
            out.append(len(literal)-1);out.extend(literal);literal.clear()
    i=0
    while i<len(raw):
        end=i+1
        while end<min(i+128,len(raw)) and raw[end]==raw[i]: end+=1
        if end-i>=3:
            flush();out.extend([127+end-i,raw[i]])
        else:
            for v in raw[i:end]:
                literal.append(v)
                if len(literal)==128: flush()
        i=end
    flush()
    return b"\1"+out if len(out)<len(raw) else b"\0"+raw

def decompress(block,n):
    need(1<len(block)<=GROUP+1 and 0<n<=GROUP,"invalid block")
    if block[0]==0:
        need(len(block)==n+1,"wrong length")
        return block[1:]
    need(block[0]==1,"unknown codec")
    out=bytearray();p=1
    while p<len(block):
        tag=block[p];p+=1
        k=(tag&127)+1
        need(k<=n-len(out),"output overflow")
        if tag&128:
            need(p<len(block),"short repeat")
            out.extend(block[p:p+1]*k);p+=1
        else:
            need(k<=len(block)-p,"short literal")
            out.extend(block[p:p+k]);p+=k
    need(len(out)==n,"truncated block")
    return bytes(out)

def pack2(name,rev,files,deps):
    need(valid(name,True) and 0<rev<2**32 and 1<=len(files)<=16,"invalid package")
    need(len(deps)<=8 and sum(map(len,files.values()))<=MAXDATA,"too many dependencies or data > 8 MiB")
    meta=bytearray(HEADER.pack(b'NPKG',2,name.encode(),rev,len(files))+struct.pack(">I",len(deps)))
    payload=bytearray()
    for dep,minimum in sorted(deps.items()):
        need(valid(dep,True) and dep!=name and 0<minimum<2**32,"invalid dependency")
        meta+=DEP.pack(dep.encode(),minimum)
    for leaf,raw in sorted(files.items()):
        need(valid(leaf,False),"invalid file: "+leaf)
        meta+=FILE.pack(leaf.encode(),len(raw))
        for i in range(0,len(raw),GROUP):
            part=raw[i:i+GROUP];meta+=repo.sha(part)
            enc=compress(part)
            payload+=struct.pack(">H",len(enc))+enc
    need(len(meta)<=10240,"manifest too large")
    return bytes(meta+payload)

def unpack2(blob):
    need(len(blob)>=44,"short header")
    magic,v,raw,rev,num=HEADER.unpack_from(blob)
    name=field(raw,True)
    count=int.from_bytes(blob[40:44],"big")
    need(magic==b'NPKG' and v==2 and rev and 1<=num<=16 and count<=8,"bad header")
    pos=44;deps={};files={};groups=[];total=0
    for _ in range(count):
        need(len(blob)-pos>=28,"short dependency")
        key,minimum=DEP.unpack_from(blob,pos);pos+=28
        dep=field(key,True)
        need(minimum and dep!=name and dep not in deps,"bad dependency")
        deps[dep]=minimum
    for _ in range(num):
        need(len(blob)-pos>=52,"short entry")
        key,n=FILE.unpack_from(blob,pos);pos+=52
        leaf=field(key,False);total+=n
        need(leaf not in files and total<=MAXDATA,"duplicate or oversized entry")
        files[leaf]=n
        for i in range(0,n,GROUP):
            need(len(blob)-pos>=32,"missing hash")
            groups.append((min(n-i,GROUP),blob[pos:pos+32]));pos+=32
    need(pos<=10240,"invalid manifest")
    meta=blob[:pos];parts={}
    for i,(n,h) in enumerate(groups):
        need(len(blob)-pos>=2,"missing group")
        size=int.from_bytes(blob[pos:pos+2],"big");pos+=2
        need(size<=len(blob)-pos,"missing group data")
        enc=blob[pos:pos+size];pos+=size
        need(repo.sha(decompress(enc,n))==h,"group checksum mismatch")
        parts[f"{name}.{i}.blk"]=enc
    need(pos==len(blob),"unexpected trailing bytes")
    return name,rev,meta,deps,files,parts

def read2(path,cap=MAXDATA+16384):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=cap,"bad input: "+str(path))
    with path.open('rb') as f: data=f.read(cap+1)
    need(len(data)<=cap,"oversized input")
    return data

def graph85(dependencies,revisions):
    done=set();active=set()
    def visit(name):
        if name in done: return
        need(name not in active,"dependency cycle: "+name)
        active.add(name)
        for dep,minimum in dependencies.get(name,{}).items():
            need(dep in dependencies and revisions[dep]>=minimum,f"{name} requires {dep}>={minimum} (include a v2 archive)")
            visit(dep)
        active.remove(name);done.add(name)
    for name in dependencies: visit(name)

def demo(serial,iso):
    need(2<=serial<2**32-1,"expected starting catalog sequence")
    for i in [serial,serial+1]:
        need(not (iso.parent/f"NullRepo-{i}.py").exists(),"choose two new catalog numbers")
    for version in [1,2]:
        # Mix incompressible binary data with compressible runs, not executable code.
        pattern=bytes(range(256))*128
        data=(pattern+bytes(32768))*6+bytes([version])
        base=pack2("pages",version,{"pages.dat":data,"version.txt":f"pages {version}\n".encode()}, {})
        book=pack2("manual",version,{"readme.txt":f"NullOS manual revision {version}\n".encode()},
                   {"pages":version})
        files=[]
        for name,payload in [('pages',base),('manual',book)]:
            f=iso.parent/f"{name}-{serial+version-1}.npkg"
            with f.open("xb") as stream: stream.write(payload)
            files.append(f)
        bundle(serial+version-1,iso,files)

def bundle(serial,iso,packages):
    need(2<=serial<2**32,"use a higher release number")
    need(iso.is_file() and iso.suffix.lower()==".iso" and 32774<=iso.stat().st_size<=repo.ISO_MAX,
         "expected a built NullOS ISO")
    need(re.fullmatch("[a-zA-Z0-9_.-]{1,100}",iso.name),"use a simple ISO filename")
    need(repo.KEY.is_file(),"original 7.13 signing key required; do not generate a replacement")
    output=iso.parent/("NullRepo-"+str(serial)+".py")
    need(not output.exists(),"output exists; use a new release number")
    data={"hello":repo.HELLO}
    revisions={"hello":serial}
    dependencies={};blocks={}
    for path in packages:
        item=read2(path)
        if item[:8]==b'NPKG\0\0\0\2':
            name,rev,item,deps,_,parts=unpack2(item)
            dependencies[name]=deps;blocks.update(parts)
        else: name,rev,_=parse(item)
        need(name not in data and len(data)<15,"name collision or too many packages")
        data[name]=item
        revisions[name]=rev
    graph85(dependencies,revisions)
    msg=b"NUL7"+struct.pack(">I",serial)
    for name,item in data.items():
        msg+=repo.ROW.pack(name.encode(),revisions[name],len(item),repo.sha(item))
    image=iso.read_bytes()
    need(image[32769:32774]==b"CD001","bad ISO")
    msg+=repo.ROW.pack(b"system",serial,len(image),repo.sha(image))
    sig=subprocess.check_output(["openssl","dgst","-sha256","-sign",repo.KEY],input=msg)
    repo.parse(msg+sig)
    src=Path(repo.__file__).read_text()
    prev=base64.b64encode(repo.DEMO).decode()
    need(src.count(prev)==1 and src.count("LOCAL_ISO=None")==1 and "EXTRA8={}" in src,
         "expected Chapter 8 relay template")
    extra={k+".bin":base64.b64encode(v).decode() for k,v in data.items() if k!="hello"}
    extra.update({k:base64.b64encode(v).decode() for k,v in blocks.items()})
    src=src.replace(prev,base64.b64encode(msg+sig).decode()).replace("LOCAL_ISO=None","LOCAL_ISO="+repr(iso.name))
    src=src.replace("EXTRA8={}","EXTRA8="+repr(extra))
    compile(src,str(output),"exec")
    with output.open("x") as f: f.write(src)
    print("Signed catalog",serial,"with",", ".join(data))
    print("Copy to Windows:",output,"and",iso)
    print("ISO SHA-256:",repo.sha(image).hex())

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=p.add_subparsers(required=True,dest="op")
    b=sub.add_parser("build")
    b.add_argument("name");b.add_argument("revision",type=int)
    b.add_argument("directory",type=Path);b.add_argument("output",type=Path)
    b.add_argument("--requires",action="append",default=[],metavar="NAME:MIN")
    sub.add_parser("inspect").add_argument("file",type=Path)
    for op in ("bundle","demo"):
        u=sub.add_parser(op);u.add_argument("serial",type=int);u.add_argument("iso",type=Path)
        if op=="bundle": u.add_argument("packages",type=Path,nargs="+")
    a=p.parse_args()
    if a.op=="demo": return demo(a.serial,a.iso)
    if a.op=="bundle": return bundle(a.serial,a.iso,a.packages)
    if a.op=="build":
        need(a.directory.is_dir() and not a.directory.is_symlink(),"expected flat directory")
        paths=list(a.directory.iterdir())
        need(1<=len(paths)<=16 and sum(x.stat().st_size for x in paths)<=MAXDATA,"1-16 files, total <=8 MiB")
        deps={}
        for spec in a.requires:
            name,sep,ver=spec.partition(':')
            need(sep and name not in deps and ver.isdecimal(),"use --requires name:minimum")
            deps[name]=int(ver)
        data=pack2(a.name,a.revision,{x.name:read2(x,MAXDATA) for x in paths},deps)
        with a.output.open("xb") as f: f.write(data)
    else: data=read2(a.file)
    if data[:8]==b'NPKG\0\0\0\1':
        name,rev,old=parse(data);deps={};files={k:len(v) for k,v in old.items()}
    else:
        name,rev,_,deps,files,_=unpack2(data)
    print(name,"revision",rev,"unpacked",sum(files.values()),"archive",len(data))
    for k,v in deps.items(): print("requires",k,">=",v)
    for k,n in files.items(): print("%8d  %s"%(n,k))
    print("SHA-256:",repo.sha(data).hex())

if __name__=="__main__":
    try: main()
    except (OSError,ValueError,subprocess.CalledProcessError) as e: sys.exit("npkg: "+str(e))

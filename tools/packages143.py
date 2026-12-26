"""Assemble the signed launch store. Never run code from archive inputs."""
import json,sys,tarfile
from pathlib import Path
import npkg,npkg_import
from npkg import need
SUFFIXES=('.deb',)+tuple('.tar'+ext for ext in npkg_import.EXT)
def archive(src,member,rev,tag):
    members=[member] if isinstance(member,str) else member
    need(isinstance(members,list) and all(isinstance(m,str) for m in members),
         'expected a member path or list for '+src.name)
    files=npkg_import.select(src,members)
    for leaf,elf in files.items():
        need(64<=len(elf)<=524288 and elf.startswith(b'\x7fELF\x02\x01') and
             elf[18:20]==b'\x3e\x00','expected x86-64 ELF up to 512 KiB: '+leaf)
    return npkg.pack2(tag,rev,files,{})
def build(out,rev,root=Path('packages')):
    config=root/'entries.json'
    need(not root.is_symlink() and not config.is_symlink(),'use a real packages folder and config')
    entries=json.loads(config.read_text()) if config.exists() else {}
    need(isinstance(entries,dict),'entries.json must map archives to member paths')
    files={}
    def add(name,raw):
        need(npkg.valid(name,False) and name not in files and 0<len(raw)<=1048576,'duplicate, invalid or >1 MiB: '+name)
        files[name]=raw
    def include(src,member=None):
        raw=npkg.read2(src,1048576)
        if src.suffix=='.npkg':
            name,_,_,_,_,_=npkg.unpack2(raw)
            need(name!='pkgstore','recursive store')
        else:
            need(src.name.endswith(SUFFIXES) and member is not None,'missing archive member for '+src.name)
            add(src.name+'.npkg',archive(src,member,rev,'archive'+str(len(files))))
        add(src.name,raw)
    for pkg in ('lxutils','gitmini','posix9','npy'):
        include(out/(pkg+'.npkg'))
    include(out/'lxutils.deb',['usr/bin/lprobe','usr/bin/nview'])
    include(out/'gitmini.pkg.tar.gz','usr/bin/hash-object')
    for f in sorted(root.iterdir()):
        if f.suffix=='.npkg':include(f)
        elif f.name.endswith(SUFFIXES):include(f,entries.pop(f.name,None))
    need(not entries,'unknown archive entries: '+str(list(entries)))
    need(len(files)<=16,'pkgstore limit 16 members (each archive occupies two)')
    blob=npkg.pack2('pkgstore',rev,files,{})
    npkg.unpack2(blob)
    (out/'pkgstore.npkg').write_bytes(blob)
    print('[ PACKAGES ]',', '.join(files))
if __name__=='__main__':
    try:build(Path(sys.argv[1]),int(sys.argv[2]))
    except (ValueError,OSError,tarfile.TarError,EOFError) as e:sys.exit('Packaging failed: '+str(e))

"""Produce a new, verified A/B VDI. Does not edit the ISO boot path."""
from pathlib import Path
import base64,hashlib,runpy,secrets,struct,subprocess as sp,sys,tempfile
def need(ok,why):
    if not ok:raise ValueError(why)
flags='-m64 -std=c11 -ffreestanding -fno-pie -fno-stack-protector -mno-red-zone -mgeneral-regs-only -Os -ffunction-sections -fdata-sections -Wall -Wextra -Werror'.split()
def loader(w,disk_id):
    entry=Path('boot/entry.S').read_text()
    a=entry.index('    movw $1, chunk')
    b=entry.index('    # Enable A20.',a)
    entry=entry[:a]+'    movl $98304, remaining\n\n'+entry[b:]
    for old,new in [
        ('movl $32769, lba','movl $32768, lba'),
        ('    jnz load_chunk','    jnz load_chunk\n.include "prompt11.inc"'),
        ('    movl length(%rip), %edi\n    movl checksum(%rip), %esi\n    movl memory_limit(%rip), %edx',
         '    movl memory_limit(%rip), %edi\n    movzbl key11(%rip), %esi')]:
        need(entry.count(old)==1,'unexpected stage two: '+old)
        entry=entry.replace(old,new)
    entryfile=w/'disk.S';entryfile.write_text(entry)
    objs=[]
    for src in [entryfile,'slots11.c','../kernel/security/release.c','../kernel/security/crypto.c']:
        o=w/(Path(src).stem+'.o')
        sp.run(['gcc',*flags,'-DDISK_ID11='+str(disk_id)+'ULL','-c',src,'-o',o],cwd='boot',check=True)
        objs.append(o)
    sp.run(['ld','-m','elf_x86_64','--gc-sections','-T','boot/stage2.ld',*objs,'-o',w/'ab.elf'],check=True)
    sp.run(['objcopy','-O','binary',w/'ab.elf',w/'ab.bin'],check=True)
    code=(w/'ab.bin').read_bytes()
    need(0<len(code)<=16384,'stage two too large')
    print('[ OK ] A/B stage two:',len(code),'of 16384 bytes',flush=True)
    return code.ljust(16384,b'\0')
def header(cat):
    need(328<=len(cat)<=1288,'invalid catalog length')
    return (struct.pack('<8sII',b'NULAB011',len(cat),0)+cat).ljust(1536,b'\0')
def build(out,payload=None):
    iso=payload or out/'NullOS-11.0.iso'
    raw=out/'boot/nullos.img'
    need(iso.stat().st_size<=24*1024**2-1536,'ISO exceeds slot; do not distribute')
    image=iso.read_bytes()
    h=header((out/'https/index.bin').read_bytes())
    with raw.open('rb') as f:first=f.read(512)
    need(first[510:]==b'\x55\xaa','bad boot sector')
    with tempfile.TemporaryDirectory() as td:
        w=Path(td).resolve()
        disk_id=secrets.randbits(64) or 1
        prefix=first+loader(w,disk_id)+struct.pack('<8sQ',b'NULVDI11',disk_id)
        sp.run(['gcc','-I.','-Os','-Wall','-Wextra','-Werror','tools/check11.c',
            'kernel/security/release.c','kernel/security/crypto.c','-o',w/'verify'],check=True)
        sp.run([w/'verify'],input=h+image,check=True)
    name=out/'NullDisk-11.py'
    text=Path('tools/make-vdi.py').read_text().split('def main():')[0]
    need('def convert_to_vdi(' in text and 'def main(' not in text,'unexpected converter')
    with name.open('x') as f:
        f.write(text)
        for key,value in [('PREFIX',base64.b64encode(prefix)),('HEADER',base64.b64encode(h)),
                          ('ISO_HASH',hashlib.sha256(image).hexdigest()),('ISO_LENGTH',len(image))]:
            f.write(key+'='+repr(value)+'\n')
        f.write(Path('tools/migrate11.inc').read_text())
    runpy.run_path(str(name))['migrate'](raw,out/'NullOS-11.vdi',iso)
    print('[ OK ] Fresh VDI:',out/'NullOS-11.vdi')
    print('Optional offline RAW migration tool:',name)
if __name__=='__main__':build(Path(sys.argv[1]))

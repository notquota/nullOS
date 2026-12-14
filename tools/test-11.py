"""Local fixtures only. No real disk writes, private release key or external network."""
import hashlib,struct,subprocess as sp,sys,tempfile,shutil
from pathlib import Path
import disk11
def run(*args,**kw):sp.run(args,check=True,timeout=90,**kw)
def fixture(w,serial,key):
    payload=b'\xeb\x08NULK0011'+bytes([serial])*135791
    iso=bytearray((33+(len(payload)+2047)//2048)*2048)
    iso[32769:32774]=b'CD001'
    struct.pack_into('<4sIII',iso,32*2048,b'NSK1',len(payload),sum(payload),0)
    iso[33*2048:33*2048+len(payload)]=payload
    data=struct.pack('>4sI24sII32s',b'NUL7',serial,b'system',serial,len(iso),hashlib.sha256(iso).digest())
    sig=sp.check_output(['openssl','dgst','-sha256','-sign',key],input=data)
    p=w/str(serial);p.write_bytes(disk11.header(data+sig)+iso)
    return p
def suite(w):
    for unit in ['kernel/mm/pmm.c','kernel/drivers/ata.c','kernel/arch/x86_64/kernel_entry.S','kernel/shell/help.c']:
        run('gcc',*disk11.flags,'-c',unit,'-o',w/'unit.o')
    disk11.loader(w,42)
    key=w/'temporary.pem'
    run('openssl','genrsa','-out',key,'2048',stderr=sp.DEVNULL)
    raw=sp.check_output(['openssl','rsa','-in',key,'-noout','-modulus'],text=True).strip().split('=')[1]
    (w/'release_key.h').write_text('static const uint8_t modulus713[256]={'+','.join(map(str,bytes.fromhex(raw)))+'};\n')
    shutil.copyfile('kernel/security/release.c',w/'release.c')
    run('gcc','-std=c11','-Wall','-Wextra','-Werror','-Os','-I.','-Ikernel/security','tools/model11.c',
        w/'release.c','kernel/security/crypto.c','-o',w/'model')
    run(w/'model',*[fixture(w,i,key) for i in range(11,14)])
if __name__=='__main__':
    if not __debug__:sys.exit('Run tests without -O')
    with tempfile.TemporaryDirectory(prefix='nullos11-') as td:suite(Path(td).resolve())

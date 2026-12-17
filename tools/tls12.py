"""Build only the pinned BearSSL snapshot bundled with NullOS. No downloads."""
from pathlib import Path
import base64,concurrent.futures,hashlib,json,re,subprocess as sp,sys,zlib
TOOLS=Path(__file__).resolve().parent
HASH='ef95158233fd6be3a56df248c272ba3c41bb0aeedbc3eece54c5f22d96bcf46f'
def unpack(out):
    blob=(TOOLS/'bearssl12.src').read_bytes()
    packed=base64.b85decode(b''.join(blob.split()))
    if hashlib.sha256(packed).hexdigest()!=HASH:raise ValueError("Damaged BearSSL source snapshot")
    for path,src in json.loads(zlib.decompress(packed)).items():
        if not re.fullmatch(r'(src|inc)/[A-Za-z0-9_/]+\.[ch]',path):raise ValueError(path)
        f=out/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(src.encode())
def build(w):
    w=Path(w).resolve()
    unpack(w)
    opts='-m64 -Os -std=c11 -ffreestanding -fno-builtin -fno-pie -fno-stack-protector -fno-asynchronous-unwind-tables -mno-red-zone -mgeneral-regs-only -ffunction-sections -fdata-sections -fno-zero-initialized-in-bss -DBR_USE_URANDOM=0 -DBR_USE_GETENTROPY=0 -DBR_RDRAND=0 -DBR_USE_UNIX_TIME=0 -DBR_AES_X86NI=0 -DBR_SSE2=0 -DBR_USE_WIN32_TIME=0 -DBR_USE_WIN32_RAND=0'.split()
    def one(src):
        obj=src.with_suffix('.o')
        sp.run(['gcc',*opts,'-I',w/'inc','-I',w/'src','-c',src,'-o',obj],check=True)
        return obj
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        obj=list(pool.map(one,sorted((w/'src').rglob('*.c'))))
    sp.run(['ar','rcs',w/'libbear12.a',*obj],check=True)
if __name__=='__main__':build(Path(sys.argv[1]))

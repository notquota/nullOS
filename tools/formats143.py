"""Build compact filesystem templates for the NullOS image writer."""
import os,shutil,struct,subprocess as sp,sys,tempfile
from pathlib import Path
import npkg
from npkg import need
SIZE=64*1024*1024
BLOCK=4092
COUNT=(SIZE+BLOCK-1)//BLOCK
def utility(name):
    return shutil.which(name,path=os.defpath+':/usr/sbin:/sbin:'+os.environ.get('PATH',''))
def fat32(path):
    sectors=SIZE//512
    fat=1024
    clusters=sectors-32-2*fat
    need(65525<=clusters and clusters+2<=fat*128,'invalid FAT geometry')
    boot=bytearray(512)
    boot[:11]=b'\xeb\x58\x90NULLOS  '
    struct.pack_into('<HBHBHHBHHHII',boot,11,512,1,32,2,0,0,248,0,63,255,0,sectors)
    struct.pack_into('<IHHIHH',boot,36,fat,0,0,2,1,6)
    struct.pack_into('<BBBI11s8s',boot,64,128,0,41,0x14300001,b'NO NAME    ',b'FAT32   ')
    boot[90:94]=b'\xfa\xf4\xeb\xfd'
    boot[510:]=b'\x55\xaa'
    info=bytearray(512)
    struct.pack_into('<I',info,0,0x41615252)
    struct.pack_into('<III',info,484,0x61417272,clusters-1,3)
    struct.pack_into('<I',info,508,0xaa550000)
    with path.open('xb') as f:
        f.truncate(SIZE)
        for sector in (0,6):
            f.seek(sector*512);f.write(boot);f.write(info)
        for sector in (32,32+fat):
            f.seek(sector*512);f.write(struct.pack('<III',0x0ffffff8,0xffffffff,0x0fffffff))
    if utility('fsck.fat'):sp.run([utility('fsck.fat'),'-n',path],check=True)
def ntfs(path):
    with path.open('xb') as f:f.truncate(SIZE)
    sp.run([utility('mkntfs'),'-F','-Q','-s','512','-c','4096','-p','0','-H','255','-S','63','-L','NULLDATA',path],check=True)
    if utility('ntfsfix'):sp.run([utility('ntfsfix'),'-n',path],check=True)
def encode(path,kind):
    need(path.stat().st_size==SIZE,'unexpected image size')
    if utility('blkid'):
        fmt=sp.check_output([utility('blkid'),'-p','-s','TYPE','-o','value',path]).strip()
        need(fmt=={'fat32':b'vfat','ntfs':b'ntfs'}[kind],'bad filesystem type')
    buf=bytearray(struct.pack('>4sII',b'F143' if kind=='fat32' else b'N143',SIZE,COUNT))
    zero=bytes(BLOCK)
    payload=bytearray()
    with path.open('rb') as f:
        for i in range(COUNT):
            part=f.read(BLOCK)
            buf+=struct.pack('>I',len(payload))
            if part!=zero[:len(part)]:
                enc=npkg.compress(part)
                need(npkg.decompress(enc,len(part))==part,'compression mismatch')
                payload+=enc
    buf+=struct.pack('>I',len(payload))+payload
    need(len(buf)<=1048576,'template too large')
    return bytes(buf)
def build(out,serial,fat_only=False):
    files={}
    with tempfile.TemporaryDirectory() as td:
        for kind,writer in [('fat32',fat32),('ntfs',ntfs)]:
            if kind=='ntfs' and fat_only:continue
            image=Path(td)/(kind+'.img')
            writer(image)
            files[kind+'.seed']=encode(image,kind)
            print('[ IMAGE ]',kind,len(files[kind+'.seed']),'bytes packed')
    data=npkg.pack2('formats',serial,files,{})
    npkg.unpack2(data)
    (out/'formats.npkg').write_bytes(data)
if __name__=='__main__':
    fat_only=os.environ.get('NULLOS_FAT_ONLY')=='1'
    if not fat_only and not utility('mkntfs'):
        sys.exit('Install ntfs-3g on your build host first, or explicitly set NULLOS_FAT_ONLY=1 for a FAT32-only build.')
    if sys.argv[1:]!=['--check']:build(Path(sys.argv[1]),int(sys.argv[2]),fat_only)

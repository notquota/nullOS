"""Exercise the real importer and shell filesystem code on disposable data."""
from pathlib import Path
import io,json,shutil,subprocess as sp,tempfile,tarfile,sys,struct
import packages143,formats143,npkg,npkg_import

def run(*args,**kw):sp.run(args,check=True,timeout=150,**kw)
def suite(t):
    d=t/'17';d.mkdir()
    for script in ['compat/packages','ch9/build','npy/build']:
        run('bash','userspace/'+script+'.sh',d,'17')
    root=t/'packages';root.mkdir()
    files={}
    for suffix,mode in [('tar.gz','w:gz'),('tar.xz','w:xz'),('pkg.tar','w')]:
        leaf='test.'+suffix
        with tarfile.open(root/leaf,mode) as a:
            if suffix=='pkg.tar':a.add(d/'arch/.PKGINFO',arcname='.PKGINFO')
            a.add(d/'lprobe',arcname='bin/probe')
            a.add(d/'nview',arcname='bin/view')
        files[leaf]=['bin/probe','bin/view']
        blob=packages143.archive(root/leaf,files[leaf],17,'multi')
        assert set(npkg.unpack2(blob)[4])=={'probe','view'}
    deb=packages143.archive(d/'lxutils.deb',['usr/bin/lprobe','usr/bin/nview'],17,'multi')
    assert set(npkg.unpack2(deb)[4])=={'lprobe','nview'}
    (root/'entries.json').write_text(json.dumps(files))
    (root/'extra.npkg').write_bytes((d/'lxutils.npkg').read_bytes())
    packages143.build(d,17,root)
    for bad in ['../bin/probe','/bin/probe','link']:
        with tarfile.open(t/'bad.tar','w') as a:
            member=tarfile.TarInfo(bad)
            if bad=='link':member.type=tarfile.SYMTYPE;member.linkname='bin/probe'
            a.addfile(member,io.BytesIO())
        try:npkg_import.select(t/'bad.tar',['link'])
        except ValueError:pass
        else:raise AssertionError(bad)
    fat_only=not formats143.utility('mkntfs')
    if fat_only:print('[ SKIP ] NTFS integration requires ntfs-3g',flush=True)
    formats143.build(d,17,fat_only)
    key=t/'mock.pem'
    run('openssl','genrsa','-out',key,'2048',stderr=sp.DEVNULL)
    m=sp.check_output(['openssl','rsa','-in',key,'-noout','-modulus'],text=True).strip().split('=')[1]
    (t/'release_key.h').write_text('static const uint8_t modulus713[256]={'+','.join(map(str,bytes.fromhex(m)))+'};\n')
    shutil.copyfile('kernel/security/release.c',t/'release.c')
    msg=b'NUL7'+struct.pack('>I',17)
    for name in ['lxutils','npy','pkgstore','formats']:
        _,rev,meta,_,_,parts=npkg.unpack2((d/(name+'.npkg')).read_bytes())
        msg+=npkg.repo.ROW.pack(name.encode(),rev,len(meta),npkg.repo.sha(meta))
        (d/('GET '+name)).write_bytes(meta)
        for part,blob in parts.items():
            k,b,_=part.split('.')
            (d/('B '+k+' '+b)).write_bytes(blob)
    sig=sp.check_output(['openssl','dgst','-sha256','-sign',key],input=msg)
    (d/'INDEX').write_bytes(msg+sig)
    (d/'U START').write_bytes(b'R');(d/'U SOURCE').write_bytes(b'fixture')
    run('bash','userspace/native/native.sh',t)
    run('gcc','-DTEST143','-std=c11','-Wall','-Wextra','-Werror','-m64','-Os','-mgeneral-regs-only',
        '-no-pie','-fdata-sections','-ffunction-sections','-Wl,--gc-sections','-I.','-Ikernel/security',
        'tools/model10.c',t/'release.c','kernel/security/crypto.c','kernel/fs/directory.c',
        'kernel/process/native.c','kernel/process/elf.c',t/'libnull.so.blob.o',t/'nread.blob.o',
        '-Wl,-z,noexecstack','kernel/fs/nullfs.c','kernel/fs/remove.c','kernel/fs/rootfs.c','-o',t/'suite')
    with (t/'scratch.img').open('wb') as f:f.truncate(160*1024**2)
    run(sys.executable,'tools/format-nullfs.py',t/'scratch.img')
    run(t/'suite',cwd=t)
    for kind,fmt in [('fat32','vfat'),('ntfs','ntfs')]:
        if kind=='ntfs' and fat_only:continue
        image=t/(kind+'.out')
        assert image.stat().st_size==formats143.SIZE
        with image.open('rb') as f:
            sector=f.read(512)
            assert sector[510:]==b'\x55\xaa'
            f.seek(6*512 if kind=='fat32' else formats143.SIZE-512)
            assert f.read(512)==sector
        if formats143.utility('blkid'):
            assert sp.check_output([formats143.utility('blkid'),'-p','-s','TYPE','-o','value',image]).strip()==fmt.encode()
        check=formats143.utility('fsck.fat' if kind=='fat32' else 'ntfsfix')
        if check:run(check,'-n',image)
        print('PASS: guest-created',kind,'image')
with tempfile.TemporaryDirectory() as tmp:suite(Path(tmp))

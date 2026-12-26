"""Offline compatibility and package tests, x86-64 Linux build host only."""
import io, subprocess as sp, sys, tarfile, tempfile
from pathlib import Path
import npkg, npkg_import

def run(*cmd):
    sp.run(cmd,check=True,timeout=60)
def get(*cmd):
    return sp.check_output(cmd,timeout=15)
def bad(fn,*args):
    try: fn(*args)
    except (ValueError,tarfile.TarError): return
    raise AssertionError('bad input accepted')

def suite(d):
    run('bash','userspace/compat/packages.sh',d)
    probe=d/'lprobe';git=d/'hash-object';view=d/'nview'
    assert b'getpid + yield + write OK' in get(probe)
    note=d/'note'
    for n in (0,1,47,48,49,55,56,63,64,65,511,512,513,4096,1048576):
        note.write_bytes((bytes(range(256))*(n//256+1))[:n])
        # Keep the reference outside the project's repository.
        expected=sp.check_output(['git','hash-object','--no-filters',note],cwd=d,timeout=15)
        assert get(git,note)==expected
    note.write_bytes(b'hello\n')
    assert get(git,note)==b'ce013625030ba8dba906f756967f9e9ca394464a\n'
    note.write_bytes(b'h\ti\x01\n'+b'x'*79+b'\n')
    assert get(view,note)==b'nview | read only\nh   i?\n'+b'x'*79+b'\n[end]\n'
    print('PASS: Linux executables, terminal preview and 15 Git comparisons',flush=True)
    for pkg,files in [('lxutils',{'lprobe':probe,'nview':view,'hello.txt':d/'deb/usr/share/lxutils/hello.txt'}),
                      ('gitmini',{'hash-object':git})]:
        blob=(d/(pkg+'.npkg')).read_bytes()
        name,rev,manifest,deps,sizes,parts=npkg.unpack2(blob)
        assert (name,rev,deps)==(pkg,1,{}) and sizes=={k:v.stat().st_size for k,v in files.items()}
        for i,(leaf,path) in enumerate(sorted(files.items())):
            assert npkg.decompress(parts[f'{pkg}.{i}.blk'],sizes[leaf])==path.read_bytes()
        bad(npkg.unpack2,blob[:-1])
    bad(npkg_import.select,d/'lxutils.deb',['usr/bin/missing'])
    bad(npkg_import.deb,b'!<arch>\nshort')
    for name,typ in [('../escape',b'0'),('/absolute',b'0'),('usr/test',b'2'),('usr/test',b'1'),('usr/test',b'5'),('usr/test',b'0')]:
        path=d/'invalid.pkg.tar'
        with tarfile.open(path,'w') as tar:
            m=tarfile.TarInfo('.PKGINFO');m.size=1;tar.addfile(m,io.BytesIO(b'x'))
            f=tarfile.TarInfo(name);f.type=typ;tar.addfile(f)
            if typ==b'0':tar.addfile(tarfile.TarInfo('usr/test'))
        bad(npkg_import.select,path,['usr/test'])
    print('PASS: Debian and Arch extraction, exact package round trips and rejected malformed inputs',flush=True)
    run('bash','userspace/native/native.sh',d)
    run('gcc','-std=c11','-Os','-Wall','-Wextra','-Werror','-I.','-no-pie','-Wl,-z,noexecstack',
        'userspace/compat/model.c','kernel/process/elf.c','kernel/process/native.c',
        'kernel/process/user_task.c',d/'libnull.so.blob.o','-o',d/'model')
    run('gcc','-m64','-c','userspace/compat/relative.S','-o',d/'relative.o')
    for binding in ('lazy','now'):
        print('Checking static PIE with -z '+binding,flush=True)
        run('ld','-m','elf_x86_64','-pie','--no-dynamic-linker','--hash-style=sysv',
            '-z','noexecstack','-z','separate-code','-z','max-page-size=4096',
            '-z',binding,'--build-id=none','-e','_start','-o',d/'relative',d/'relative.o')
        run(d/'model',probe,git,view,d/'nread',d/'relative')
    # Also exercise the build host's default static PIE configuration.
    run('gcc','-nostdlib','-static-pie','-Wl,--build-id=none','userspace/compat/relative.S','-o',d/'relative')
    run(d/'model',probe,git,view,d/'nread',d/'relative')

if __name__=='__main__':
    if not __debug__:sys.exit("Use normal Python, not -O")
    with tempfile.TemporaryDirectory(prefix='lx813-') as d:suite(Path(d))

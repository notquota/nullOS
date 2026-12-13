"""Offline smoke tests for NullOS 9: does not read the user's signing key."""
import contextlib,io,sys,os,tempfile,subprocess as sp,shutil,types,runpy,re,time
from pathlib import Path
from unittest.mock import patch
def run(*cmd,**kw):
    sp.run(cmd,check=True,timeout=60,**kw)
def rejected(fn,*args):
    try:fn(*args)
    except (KeyError,ValueError,OSError):return
    raise AssertionError('unexpected acceptance')
def suite(d):
    run('bash','userspace/ch9/build.sh',d)
    run('bash','userspace/native/native.sh',d)
    p=d/'posix9'
    run(p/'io9',d/'result')
    assert (d/'result').read_bytes().endswith(b'passed.\n')
    run(p/'pipe9')
    assert b'Key: Z' in sp.check_output([p/'tty9'],input=b'Z',timeout=4)
    run('gcc','-std=c11','-Wall','-Wextra','-Werror','-Os','-I.','-no-pie','-Wl,-z,noexecstack',
        'userspace/ch9/model.c','kernel/process/elf.c','kernel/process/native.c','kernel/process/user_task.c',
        d/'libnull.so.blob.o','-o',d/'model9')
    run(d/'model9',p/'io9',p/'pipe9',p/'tty9')
    # Isolated throwaway key and fixture. Do not trust a test image for boot.
    key=d/'.config/nullos/release713.pem';key.parent.mkdir(parents=True)
    run('openssl','genrsa','-out',key,'2048')
    m=sp.check_output(['openssl','rsa','-in',key,'-modulus','-noout']).decode().strip().split('=')[1].lower()
    for leaf in ['publish9.py','repo713.py','npkg.py','relay9.inc']:shutil.copyfile(Path('tools')/leaf,d/leaf)
    repo=d/'repo713.py'
    repo.write_text(re.sub('MODULUS=int\\("[0-9a-fA-F]+"','MODULUS=int("'+m+'"',repo.read_text()))
    iso=d/'test.iso';iso.write_bytes(bytes(32769)+b'CD001')
    with open(os.devnull,"wb") as sink:
        run(sys.executable,"-B",d/"publish9.py","8",iso,d/"posix9.npkg",env=dict(os.environ,HOME=str(d)),stdout=sink)
    h=runpy.run_path(str(d/'NullRepo-8.py'))
    base=h['Repo'](types.SimpleNamespace(local=None,origin=None,mirror=None))
    g=h['Git9'](str(d/'NullPackages.bundle'),base)
    assert g.serve(b'INDEX')==base.index and b'posix9.bin' in g.serve(b'G FILES')
    assert g.serve(b'G HEAD') in (g.head.encode(),) and b'packages 8' in g.serve(b'G LOG')
    assert b'git version' in g.serve(b'G VERSION')
    assert g.serve(b'GET posix9')==base.serve(b'GET posix9')
    assert g.serve(b'B posix9 1')==base.serve(b'B posix9 1')
    rejected(g.serve,b'G arbitrary')
    def broken(leaf,cap):
        raw=base.read(leaf,cap)
        return raw[:-1] if leaf.endswith('.blk') else raw
    rejected(h['checkpackages9'],broken,base.index)
    rejected(h['checkpackages9'],base.read,base.index[:-1]+bytes([base.index[-1]^1]))
    rejected(h['https'],'http://example.invalid/','index.bin',1288)
    g.source=str(d/"missing.bundle")
    with contextlib.redirect_stdout(io.StringIO()):g.background()
    assert 'failed' in g.state and g.serve(b'INDEX')==base.index
    g.tmp.cleanup()
    print('PASS: Git fetch, data blocks, rollback on failed fetch, damaged data/signature and plaintext rejection')
    with patch('shutil.which',return_value='/test/nano'),patch('subprocess.check_output',return_value=b'GNU nano'):
        with contextlib.redirect_stdout(io.StringIO()):editor=h["Nano9"](base)
    q=b'N '+editor.code+b' '
    rejected(editor.serve,b'N wrong START')
    assert editor.serve(q+b'START')==b'OK'
    assert editor.serve(q+b'D 4869')==b'OK'
    rejected(editor.serve,q+b'D 00')
    def fake(cmd,cwd,**kw):
        fn=Path(cwd)/'note.txt';assert fn.read_bytes()==b'Hi'
        fn.write_bytes(b'Hi!')
    with patch('builtins.input',return_value='YES'),patch('subprocess.run',side_effect=fake):
        assert editor.serve(q+b'EDIT')==b'OK'
        for _ in range(200):
            if editor.phase!='editing':break
            time.sleep(.01)
    assert editor.serve(q+b'READ')==b'=Hi!'
    rejected(editor.serve,q+b'READ')
    print('PASS: paired edit protocol with mock editor, single-use code, invalid text rejection')
if __name__=='__main__':
    if not __debug__:sys.exit('Use Python without -O.')
    with tempfile.TemporaryDirectory(prefix='ch9-') as d:suite(Path(d))

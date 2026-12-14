"""No network or production key required. Build and test only local fixtures."""
import contextlib,io,runpy,shutil,sys,tempfile,time,subprocess as sp
from pathlib import Path
from types import SimpleNamespace
import npkg,publish10

def run(*args,**kw):sp.run(args,check=True,timeout=100,**kw)
def suite(w):
    for unit in ['kernel/shell/commands.c','kernel/shell/shell.c','kernel/drivers/vga.c']:
        run('gcc','-m64','-ffreestanding','-mno-red-zone','-mgeneral-regs-only','-fno-stack-protector',
            '-fno-pie','-Os','-std=c11','-Wall','-Wextra','-Werror','-c',unit,'-o',w/'test.o')
    key=w/'test.pem'
    run('openssl','genrsa','-out',key,'2048',stderr=sp.DEVNULL)
    m=sp.check_output(['openssl','rsa','-in',key,'-noout','-modulus'],text=True).strip().split('=')[1].lower()
    (w/'release_key.h').write_text('static const uint8_t modulus713[256]={'+','.join(map(str,bytes.fromhex(m)))+'};\n')
    shutil.copyfile('kernel/security/release.c',w/'release.c')
    lib=npkg.repo
    (w/'relay.py').write_text(Path(lib.__file__).read_text().replace(format(lib.MODULUS,'x'),m))
    lib.__file__=str(w/'relay.py');lib.KEY=key;lib.MODULUS=int(m,16)
    for i in range(10,14):
        d=w/str(i);d.mkdir()
        iso=d/'NullOS.iso';iso.write_bytes(bytes(32769)+b'CD001'+bytes([i])*810000)
        git=d/'gitmini.npkg';docs=d/'manual.npkg'
        git.write_bytes(npkg.pack2('gitmini',i,{'tool':str(i).encode()},{}))
        files={'big.txt':b'abc'*33000}
        if i!=12:files['readme']=str(i).encode()
        docs.write_bytes(npkg.pack2('manual',i,files,{'gitmini':i}))
        with contextlib.redirect_stdout(io.StringIO()):
            publish10.main([str(i),iso,git,docs])
        h=runpy.run_path(str(d/f'NullRepo-{i}.py'))
        a=SimpleNamespace(local=None,origin=None,mirror=None,git_bundle=None,git_url=None)
        base=h['Repo'](a)
        for name in base.rows:
            if name!='system':(d/('GET '+name)).write_bytes(base.serve(b'GET '+name.encode()))
        for leaf in h['EXTRA8']:
            if leaf.endswith('.blk'):
                k,b,_=leaf.split('.');req='B '+k+' '+b
                (d/req).write_bytes(base.serve(req.encode()))
        for k,v in {'INDEX':base.index,'U START':b'R','U SOURCE':b'https://github.com/notquota/nullOS',
                    'U CANCEL':b'K',f'U CHECK {i}':b'P' if i==11 else b'C'}.items():(d/k).write_bytes(v)
    h=runpy.run_path(str(w/'10/NullRepo-10.py'))
    bundle=w/'local.bundle';shutil.copyfile(w/'10/NullPackages.bundle',bundle)
    a.git_bundle=bundle
    git=h['Git9'](str(bundle),h['Repo'](a))
    server=h['Update10'](git,a)
    assert server.serve(b'U SOURCE')==b'NullPackages.bundle'
    assert server.serve(b'U CHECK 10')==b'C'
    shutil.copyfile(w/'11/NullPackages.bundle',bundle)
    state=server.serve(b'U START')
    for _ in range(500):
        if state!=b'W':break
        time.sleep(.02);state=server.serve(b'U STATE')
    assert state==b'R' and server.serve(b'U CHECK 11')==b'P'
    iso=(w/'11/NullOS.iso').read_bytes()
    pieces=[server.serve(b'U KERNEL 11 '+str(i).encode()) for i in range((len(iso)+65535)//65536)]
    assert b''.join(pieces)==iso and max(map(len,pieces))==65536
    with contextlib.redirect_stdout(io.StringIO()):
        for q in [b'U KERNEL 10 0',b'U KERNEL 11 999',b'U KERNEL 11 -1']:
            assert server.serve(q)==b''
    print('PASS: pinned ISO chunks from Git, stale release and invalid ranges rejected',flush=True)
    assert server.serve(b'U CHECK 11')==b'P'
    assert server.serve(b'U ISO 11')[0]<100
    assert server.serve(b'U CANCEL')==b'K' and not list(server.stage.iterdir())
    assert server.serve(b'U CHECK 11')==b'P'
    steps=[server.serve(b'U ISO 11')[0] for _ in range(4)]
    assert steps==sorted(steps) and 0<steps[0]<100 and steps[-1]==100
    assert server.serve(b'U CHECK 11')==b'S'
    out=list(server.stage.glob('*.iso'));assert len(out)==1
    assert out[0].read_bytes()==(w/'11/NullOS.iso').read_bytes()
    out[0].write_bytes(b"conflict")
    with contextlib.redirect_stdout(io.StringIO()):assert not server.serve(b'U CHECK 11')
    assert out[0].read_bytes()==b"conflict"
    assert (w/'10/NullOS.iso').read_bytes()[-1]==10
    git.tmp.cleanup()
    print('PASS: real Git refresh, unchanged ISO, cancellation, verified exclusive staging',steps,flush=True)
    run('gcc','-std=c11','-Wall','-Wextra','-Werror','-m64','-Os','-mgeneral-regs-only',
        '-no-pie','-fdata-sections','-ffunction-sections','-Wl,--gc-sections','-I.','-Ikernel/security',
        'tools/model10.c',w/'release.c','kernel/security/crypto.c','kernel/fs/directory.c',
        'kernel/fs/nullfs.c','kernel/fs/remove.c','kernel/fs/rootfs.c','-o',w/'suite')
    with (w/'scratch.img').open('wb') as f:f.truncate(96*1024**2)
    run(sys.executable,'tools/format-nullfs.py',w/'scratch.img')
    run(w/'suite',cwd=w)
if __name__=='__main__':
    if not __debug__:sys.exit('Use normal Python, not -O.')
    with tempfile.TemporaryDirectory(prefix='nullos10-') as d:suite(Path(d))

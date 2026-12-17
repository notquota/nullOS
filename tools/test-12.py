"""Local HTTPS fixtures with a disposable CA. No Internet or signing key needed."""
import ssl,tempfile,threading,subprocess as sp,socketserver,sys,os
from pathlib import Path
import roots12,tls12,runpy
def run(*args,**kw):sp.run(args,check=True,timeout=90,**kw)
class Peer(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            s=self.server.ctx.wrap_socket(self.request,server_side=True)
            with s:
                q=b''
                while b'\r\n\r\n' not in q:
                    t=s.recv(2048)
                    if not t:return
                    q+=t
                    if len(q)>8192:return
                name=q.split()[1].split(b'/')[-1]
                if self.server.artifacts:
                    # A private fixture control exercises the failure path without a relay.
                    if name==b'fail-index':
                        self.server.artifacts[b'index']=self.server.artifacts[b'index-bad']
                        data=b'OK'
                    else:data=self.server.artifacts[name]
                    s.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n'%len(data)+data)
                    return
                raw=bytes(range(256))*512+b'\0\1\2'
                parts=[raw[:1],raw[1:8321],raw[8321:]]
                response={
                  b'index.bin':b'Content-Length: 2\r\n\r\nOK',
                  b'system.bin':b'Content-Length: 131075\r\n\r\n'+raw,
                  b'chunk.bin':b'Transfer-Encoding: chunked\r\n\r\n'+b''.join(b'%X\r\n'%len(p)+p+b'\r\n' for p in parts)+b'0\r\n\r\n',
                  b'long':b'Content-Length: 33\r\n\r\n'+bytes(33),
                  b'duplicate':b'Content-Length: 2\r\nContent-Length: 2\r\n\r\nOK',
                  b'both':b'Content-Length: 2\r\nTransfer-Encoding: chunked\r\n\r\nOK',
                  b'short':b'Content-Length: 8\r\n\r\nshort',
                  b'redirect':b'Content-Length: 2\r\n\r\nOK',
                  b'badchunk':b'Transfer-Encoding: chunked\r\n\r\n1\r\na\r\nXX\r\n'
                }[name]
                s.sendall((b'HTTP/1.1 302 Found\r\n' if name==b'redirect' else b'HTTP/1.1 200 OK\r\n')+response)
        except (OSError,ssl.SSLError):pass
def suite(w,lib):
    run(sys.executable,'-B','tools/roots12.py',w)
    for unit in ['kernel/drivers/https12.c','kernel/core/lib12.c','kernel/drivers/rtc.c','kernel/drivers/net.c','kernel/drivers/dhcp.c']:
        run('gcc','-std=c11','-Wall','-Wextra','-Werror','-ffreestanding','-fno-pie','-mgeneral-regs-only','-Os','-I',w,'-I',lib/'inc','-c',unit,'-o',w/'unit.o')
    run('gcc','-std=c11','-Wall','-Wextra','-Werror','-I.','-O2','tools/stream-test12.c','-o',w/'stream')
    run(w/'stream')
    runpy.run_path('tools/test-10.py')['suite'](w)
    def openssl(*cmd):run('openssl',*cmd,cwd=w,stderr=sp.DEVNULL)
    openssl('req','-new','-x509','-nodes','-newkey','rsa:2048','-days','3','-subj','/CN=Test CA','-keyout','ca.key','-out','ca.pem','-addext','basicConstraints=critical,CA:TRUE')
    openssl('req','-new','-nodes','-newkey','rsa:2048','-subj','/CN=localhost','-keyout','srv.key','-out','srv.csr')
    (w/'ext').write_text('subjectAltName=DNS:localhost\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n')
    openssl('x509','-req','-in','srv.csr','-CA','ca.pem','-CAkey','ca.key','-CAcreateserial','-days','1','-extfile','ext','-out','srv.pem')
    with socketserver.TCPServer(('127.0.0.1',0),Peer) as srv:
        srv.artifacts={}
        srv.ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        srv.ctx.load_cert_chain(w/'srv.pem',w/'srv.key')
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        for name in ['localhost','wrong.test']:
            roots12.generate(w,w/'ca.pem',['https://'+name+'/releases/'])
            run('gcc','-std=gnu11','-Wall','-Wextra','-Werror','-I.', '-I',w,'-I',lib/'inc','-Os','-no-pie','tools/loop12.c','kernel/drivers/https12.c',lib/'libbear12.a','-o',w/'probe')
            for off in ([0,7] if name=='localhost' else [-1]):
                run(w/'probe',str(srv.server_address[1]),str(off))
            if name=='localhost':
                import feed141,publish144
                root=w/'direct-release'
                root.mkdir()
                iso=root/'NullOS.iso'
                iso.write_bytes((w/'10/NullOS.iso').read_bytes())
                directory=publish144.publish(10,iso,[w/'10/gitmini.npkg',w/'10/manual.npkg'])
                assert not list(root.glob('*.py'))
                files=feed141.assemble(directory,{'manual':'Null-Any_name.141.bundle'})
                srv.artifacts={k.encode():v for k,v in files.items()}
                next_files=feed141.assemble(w/'11/https')
                srv.artifacts[b'next-index']=next_files['index']
                srv.artifacts[b'index-bad']=files['index'][:-1]+bytes([files['index'][-1]^1])
                with (w/'direct.img').open('wb') as f:f.truncate(96*1024**2)
                run(sys.executable,'tools/format-nullfs.py',w/'direct.img')
                run('gcc','-Dcrypto_random_salt=unused_salt12','-c','kernel/security/crypto.c','-Os','-o',w/'crypto.o')
                run('gcc','-std=gnu11','-Wall','-Wextra','-Werror','-I.','-Ikernel/security','-I',w,'-I',lib/'inc',
                    '-DDIRECT12','-Os','-no-pie','-fdata-sections','-ffunction-sections','-Wl,--gc-sections',
                    'tools/model10.c','tools/loop12.c','kernel/drivers/https12.c',lib/'libbear12.a',w/'release.c',
                    w/'crypto.o','kernel/fs/directory.c','kernel/fs/nullfs.c','kernel/fs/remove.c','kernel/fs/rootfs.c','-o',w/'direct')
                run(w/'direct',str(srv.server_address[1]),cwd=w)
                srv.artifacts={}
        srv.shutdown()
if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='nullos12-') as d:
        w=Path(d)
        if len(sys.argv)==1:tls12.build(w);lib=w
        else:lib=Path(sys.argv[1]).resolve()
        suite(w,lib)

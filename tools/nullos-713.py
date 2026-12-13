#!/usr/bin/env python3
"""NullOS 7.7 through 7.13 for notquota/nullOS 309013d or the stock 7.7 patch.
Run python3 tools/nullos-713.py [--check|--test|--undo build-backup-713-...]
After building: python3 tools/nullos-713.py --bundle build-713/NullOS-7.13.iso 2
Copy the ISO and NullRepo-2.py together. Only transfer a helper you built and trust.
Includes source code, offline tests, publisher and Windows loopback helper.
Requires gcc, binutils, OpenSSL CLI and Python 3 on the development machine.
"""
from pathlib import Path
import os, sys, re, hashlib, tempfile, subprocess, json, shutil, base64, struct
import importlib.util, socket, threading, ssl, http.server, argparse

D=Path('kernel/drivers')
S=Path('kernel/shell')
K=Path('kernel/security')
DH=D/'dhcp.c'
NI=S/'net.inc'
AST=S/'ast.inc'
EXTRA=[D/'inet77.h',D/'inet77.inc',S/'net77.inc']
HOST=Path('tools/repo713.py')
PUB=K/'release_key.h'
KEY=Path.home()/'.config/nullos/release713.pem'
NEW=[S/'repo.inc',K/'release.c',K/'release.h',PUB,HOST]
ALL=[DH,NI,AST,K/'crypto.c']+EXTRA+NEW
def stop(s): raise SystemExit(s)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def run(cmd,**kw): subprocess.run(list(map(str,cmd)),check=True,timeout=60,**kw)
def loadhost(p):
    spec=importlib.util.spec_from_file_location('relay713',p)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def keypair(key):
    if key.is_symlink(): stop("Refusing symlinked key")
    if not key.exists():
        key.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        pem=subprocess.check_output(['openssl','genpkey','-algorithm','RSA','-pkeyopt',
                                     'rsa_keygen_bits:2048'],stderr=subprocess.DEVNULL)
        with os.fdopen(os.open(key,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as fp:
            fp.write(pem)
    if key.stat().st_mode & 0o077: stop('Signing key must be private; use chmod 600 '+str(key))
    n=subprocess.check_output(['openssl','rsa','-in',key,'-modulus','-noout']).decode().strip()
    mod=bytes.fromhex(n.split('=')[1])
    if len(mod)!=256 or mod[0]<128: stop('Expected RSA-2048 key')
    message=b"Hello from the signed NullOS 7.13 repository!\n"
    data=b'NUL7'+struct.pack('>I24sII32s',1,b'hello',1,len(message),hashlib.sha256(message).digest())
    sig=subprocess.check_output(['openssl','dgst','-sha256','-sign',key],input=data)
    header='static const uint8_t modulus713[256]={\n'
    for i in range(0,256,16): header+='    '+','.join('0x%02x'%v for v in mod[i:i+16])+',\n'
    return header+'};\n',RELAY.replace('@MOD@',mod.hex()).replace('@DEMO@',base64.b64encode(data+sig).decode())

def check_tls(t,relay):
    class Local(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200);self.send_header('Content-Length','3');self.end_headers()
            self.wfile.write(b'yes')
        def log_message(self,*a): pass
    crt,key=t/'cert.pem',t/'tls.pem'
    run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
         '-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost',
         '-keyout',key,'-out',crt],stderr=subprocess.DEVNULL)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(crt,key)
    trust=ssl.create_default_context(cafile=str(crt))
    with http.server.HTTPServer(('127.0.0.1',0),Local) as srv:
        srv.socket=ctx.wrap_socket(srv.socket,server_side=True)
        thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
        try:
            tail=':'+str(srv.server_port)
            for h,c in [('localhost',None),('127.0.0.1',trust)]:
                try: relay.https('https://'+h+tail,'item',3,context=c)
                except ssl.SSLCertVerificationError: pass
                else: stop('Certificate rejection failed')
            assert relay.https('https://localhost'+tail,'item',3,context=trust)==b'yes'
        finally: srv.shutdown();thread.join()
    print('PASS: local HTTPS, unknown CA and wrong hostname rejection')

def test(root):
    with tempfile.TemporaryDirectory(prefix='nullos-713-test-') as td:
        t=Path(td)
        common=['gcc','-std=c11','-Wall','-Wextra','-Werror','-m64']
        for file in [DH,S/'commands.c',K/'release.c',K/'crypto.c']:
            obj=t/(file.stem+'.o')
            run(common+['-Os','-mno-red-zone','-mgeneral-regs-only','-ffreestanding',
                '-fno-stack-protector','-fno-pie','-c',file,'-o',obj],cwd=root)
            for line in subprocess.check_output(['nm',obj],text=True).splitlines():
                if re.search(r'\s[bBC]\s',line): stop('Unexpected BSS: '+line)
        (t/'test.c').write_text(TEST)
        run(common+['-O2','-no-pie','-I.',t/'test.c','-o',t/'test'],cwd=root)
        run([t/'test'],cwd=root)
        relay=loadhost(root/HOST)
        repo=relay.Repo(argparse.Namespace(local=None,origin=None,mirror=None))
        assert repo.get('hello')==relay.HELLO
        with relay.Server(repo,0) as srv:
            thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
            try:
                for req,result in [(b'PING',b'PONG'),(b'INDEX',repo.index),
                                   (b'GET hello',relay.HELLO),(b'GET ../file',b'')]:
                    with socket.create_connection(srv.server_address,3) as sock:
                        sock.sendall(req+b'\n')
                        with sock.makefile('rb') as fp:
                            assert fp.read()==struct.pack('>I',len(result))+result
            finally: srv.shutdown();thread.join()
        print('PASS: loopback relay framing and restricted package paths')
        check_tls(t,relay)
        (t/'cat').write_bytes(repo.index);(t/'data').write_bytes(relay.HELLO)
        (t/'testrepo.c').write_text(TESTREPO)
        run(common+['-O2','-no-pie','-ffunction-sections','-fdata-sections','-Wl,--gc-sections',
            '-I.',t/'testrepo.c',K/'crypto.c',K/'release.c','kernel/fs/directory.c',
            'kernel/fs/nullfs.c','kernel/fs/rootfs.c','kernel/fs/remove.c','-o',t/'fs'],cwd=root)
        with (t/'fs.img').open('wb') as disk: disk.truncate(96*1024**2)
        run([sys.executable,Path.cwd()/'tools/format-nullfs.py',t/'fs.img'])
        run([t/'fs',t/'fs.img',t/'cat',t/'data'])
def once(s,pat,fn,location):
    a=list(re.finditer(pat,s,re.M))
    if len(a)!=1: stop("Expected one "+location+"; found "+str(len(a))+". No sources changed.")
    m=a[0]
    return s[:m.start()]+fn(m)+s[m.end():]

def patch():
    for p in EXTRA:
        if p.exists(): stop(str(p)+" exists. Use --test if already installed.")
    c,sh,ast=[f.read_text() for f in (DH,NI,AST)]
    if 'inet77' in c+sh or 'input77(' in c: stop("Partial update: refusing to patch twice.")
    c=once(c,r'^static void receive\s*\(\s*unsigned\s+\w+\s*\)\s*\{',
        lambda m:'static void input77(IP,IP,unsigned,const uint8_t *,unsigned);\n\n'+m[0],"IPv4 receive() in dhcp.c")
    def hook(m):
        length,src,dst=m.groups()
        return m[0]+f"""
    /* Keep DHCP port 68 on the original path. */
    if (h[9]==6 || (h[9]==17 && g16(p+2)!=68)) {{
        input77({src},{dst},h[9],p,{length});
        return;
    }}
"""
    c=once(c,r'(length|len)\s*-=\s*hl;\s*IP\s+(source|src)\s*=\s*g32\(h\s*\+\s*12\)\s*(?:,\s*|;\s*IP\s+)(destination|dst)\s*=\s*g32\(h\s*\+\s*16\)\s*;',hook,"IPv4 address decoder")
    c+='\n#include "inet77.inc"\n'
    sh=once(sh,r'^static bool ip_cmd\s*\([^)]*\)\s*\{',lambda m:
        '#include "net77.inc"\n\n'+m[0]+"""
    if (equal(cmd,"nslookup") || equal(cmd,"http")) {
        inet_cmd77(c,equal(cmd,"http"),arg);
        return true;
    }
""","ip_cmd() in net.inc")
    sh=once(sh,r'if\s*\(\s*!ip_parse\(arg,\s*&(\w+)\)\s*\)\s*\{[^{}]*?\}',lambda m:
        'if (!ip_parse(arg,&'+m[1]+')) {\n'
        '            const char *why=inet_resolve(arg,&'+m[1]+');\n'
        '            if(why){print_line(c,why);return true;}\n        }',"ping IPv4 parser")
    sh=once(sh,r'^static void net_cmd\s*\([^)]*\)\s*\{',lambda m:m[0]+"""
    if (equal(arg,"net") && equal(rest,"internet")) {
        inet_cmd77(c,true,"example.com");
        return;
    }
""","net_cmd() in net.inc")
    ast=once(ast,r'\{\s*"net"\s*,\s*"net \[[^"]*\]"\s*,\s*"[^"]*"\s*\}',lambda m:
        m[0].replace(']"','|internet]"',1).replace('ping IPv4','ping HOST')+
        ',\n    {"internet","net internet","HTTP HEAD example.com | nslookup HOST | http HOST"}',"AST network help entry")
    return {DH:c,NI:sh,AST:ast,EXTRA[0]:HEADER,EXTRA[1]:DRIVER,EXTRA[2]:SHELL}

def bundle(iso,serial):
    """Pair an existing developer-built ISO with a signed offline demo.
    Transfer only the generated relay and ISO to the Windows host."""
    if not HOST.exists() or not KEY.is_file(): stop('Install first on the signing machine.')
    if not iso.is_file() or iso.suffix.lower()!='.iso': stop('Expected a built .iso file')
    if not re.fullmatch(r'[a-zA-Z0-9_.-]{1,100}',iso.name): stop('Use a simple ISO filename.')
    if not serial.isdecimal() or not 2<=int(serial)<2**32: stop('Use an increasing release number >=2')
    serial=int(serial)
    output=iso.parent/('NullRepo-'+str(serial)+'.py')
    if output.exists(): stop('Output exists; increase the release number.')
    relay=loadhost(HOST)
    if not 32774<=iso.stat().st_size<=relay.ISO_MAX: stop('Incorrect ISO size')
    image=iso.read_bytes()
    if image[32769:32774]!=b'CD001': stop('Not an ISO9660 image')
    data=b'NUL7'+struct.pack('>I',serial)
    for name,item in [(b'hello',relay.HELLO),(b'system',image)]:
        data+=relay.ROW.pack(name,serial,len(item),relay.sha(item))
    sig=subprocess.check_output(['openssl','dgst','-sha256','-sign',KEY],input=data)
    relay.parse(data+sig)
    src=HOST.read_text()
    prev=base64.b64encode(relay.DEMO).decode()
    if src.count(prev)!=1 or src.count('LOCAL_ISO=None')!=1: stop('Unsupported relay template.')
    src=src.replace(prev,base64.b64encode(data+sig).decode()).replace('LOCAL_ISO=None','LOCAL_ISO='+repr(iso.name))
    compile(src,str(output),'exec')
    with output.open('x') as f: f.write(src)
    print('Copy these two files to the same Windows folder:',iso,output)
    print('Run: py -3',output.name)
    print('After ast upgrade, compare the release and SHA-256. Stage a verified copy with:')
    print('py -3',output.name,'stage',serial,relay.sha(image).hex())


def integrate(key):
    if any(p.exists() for p in NEW): stop('7.13 files present. Use --test, not a second installation.')
    if any(p.exists() for p in EXTRA):
        if any(sha(p)!=digest for p,digest in OLD.items()): stop('Modified or partial 7.7: refusing to overwrite your sources.')
        out={p:p.read_text() for p in (DH,NI,AST)}
        out.update({EXTRA[0]:HEADER,EXTRA[1]:DRIVER,EXTRA[2]:SHELL})
    else: out=patch()
    ast=out[AST]
    def edit(a,b):
        nonlocal ast
        if ast.count(a)!=1: stop('AST does not match expected source: '+a)
        ast=ast.replace(a,b)
    edit('#include "net.inc"','#include "net.inc"\n#include "repo.inc"')
    edit('    char *rest=split(arg);','    char *rest=split(arg);\n    if(repo713(c,s->uid,arg,rest)) return;')
    edit('AST 1.0  |  NullOS shell 6.14','AST 1.1  |  NullOS networking 7.13')
    edit('{"update", "update", "Report updater availability. No downloads yet."}', '''{"update","update","Sync signed package catalog."},
    {"upgrade","upgrade","Verify release and show host ISO staging arguments."},
    {"get","get NAME","Verify and cache a signed data package."},
    {"https","https","Test TLS via the host relay."},
    {"sockets","net sockets | net parallel","Show active clients or test three at once."}''')
    edit('pkg [list|status|info NAME]','pkg list|status|info NAME|search [NAME]|install NAME')
    edit('Inspect local package records.','Read records or install signed data.')
    ast=once(ast,r'    else if\(equal\(arg,"update"\)\) \{[^{}]+\} else if',lambda m:'    else if','old update stub')
    out[AST]=ast
    out[S/'repo.inc']=REPO
    out[K/'release.h']=RH
    out[K/'release.c']=RC
    out[K/'crypto.c']=(K/'crypto.c').read_text()+SHA
    out[PUB],out[HOST]=keypair(key)
    return out

def restore(backup,original):
    for p in ALL:
        if original[str(p)] is not None: shutil.copy2(backup/p,p)
        elif p.exists(): p.unlink()
def main(args):
    sys.dont_write_bytecode=True
    if not __debug__: stop('Run without python -O; tests require assertions.')
    if not DH.is_file() or not HOST.parent.is_dir(): stop('Run from NullOS repository root.')
    root=Path.cwd()
    for p in ALL:
        if p.resolve()!=root/p: stop('Refusing symlink: '+str(p))
    if len(args)==3 and args[0]=='--bundle': return bundle(Path(args[1]),args[2])
    if args==['--test']: return test(root)
    if len(args)==2 and args[0]=='--undo':
        b=Path(args[1]).resolve()
        if b.parent!=root or not b.name.startswith('build-backup-713-'): stop('Wrong backup path')
        before,after=json.loads((b/'manifest.json').read_text())
        for p in ALL:
            if sha(p)!=after[str(p)] or sha(b/p)!=before[str(p)]: stop('Changed file or bad backup: '+str(p))
        restore(b,before)
        print('Restored source files. Kept signing key and VM data.')
        return
    if args not in ([],['--check']): stop('Use --test, --check, --bundle ISO SERIAL, --undo BACKUP or no arguments.')
    before={str(p):sha(p) for p in ALL}
    with tempfile.TemporaryDirectory(prefix='nullos-713-stage-') as td:
        stage=Path(td)
        key=stage/'temporary.pem' if args else KEY
        if not args and root in key.resolve().parents: stop('Signing key must be outside repository')
        out=integrate(key)
        assert set(out)==set(ALL)
        shutil.copytree('kernel',stage/'kernel',symlinks=True)
        (stage/'tools').mkdir()
        for f,data in out.items():
            if (stage/f).resolve()!=stage/f: stop('Unexpected symlink')
            (stage/f).write_text(data)
        test(stage)
        if args: print('Preflight passed. No changes.');return
        if any(sha(p)!=before[str(p)] for p in ALL): stop('Sources changed during tests. Retry.')
        b=Path(tempfile.mkdtemp(prefix='build-backup-713-',dir='.'))
        for p in ALL:
            if p.exists():
                (b/p).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,b/p)
        (b/'manifest.json').write_text(json.dumps([before,{str(p):sha(stage/p) for p in ALL}]))
        try:
            for p in ALL: shutil.copyfile(stage/p,p)
        except BaseException:
            restore(b,before);raise
        print('Installed NullOS 7.7-7.13. Keep this private key outside git and back it up:',key)
        print('Undo sources: python3 tools/nullos-713.py --undo',b.name)

OLD={
D/'inet77.h':'a2782aca45521a5f5b9935c48af6aad3a6030c6819f58226538a680e55569acb',
D/'inet77.inc':'26bca1da7d4319db65d34e6fc1a6e841ee21de1438da863299e576dc5b29ddc1',
S/'net77.inc':'8b03a312679a38642966e90ec05389c061a4e4b507e4294da388e7ea5ea54a56',
}

HEADER=r'''#pragma once
#include "ipv4.h"

/* Blocking, shell context with PIT enabled; one transaction per call.
 * NULL means success. Both functions set *used to received bytes. */
const char *inet_udp_exchange(IP remote, uint16_t port,
    const uint8_t *query, unsigned length, uint8_t *out, unsigned cap, unsigned *used);
const char *inet_tcp_exchange(IP remote, uint16_t port,
    const uint8_t *query, unsigned length, uint8_t *out, unsigned cap, unsigned *used);
const char *inet_resolve(const char *host, IP *address);
const char *inet_http_head(const char *host, IP *remote, const char **summary);

/* Three concurrent one-shot TCP clients plus one legacy transaction.
 * Shell context only; the caller keeps out[] alive until close. The request
 * is copied. Construction may block for ARP. Pump until socket_done() is true.
 * No listeners, server sockets, streams, TLS, or user-mode ABI here. */
#define INET_CLIENTS 3u
const char *socket_start(unsigned slot, IP remote,uint16_t port,
    const uint8_t *query,unsigned length,uint8_t *out,unsigned cap);
void socket_pump(void);
bool socket_done(unsigned slot,unsigned *received,const char **error);
void socket_close(unsigned slot);
unsigned socket_count(void);
'''

DRIVER=r'''/* Included once, after the Chapter 7.5 IPv4 driver. This is not a socket server. */
#include "inet77.h"

enum { J_IDLE, J_UDP, J_SYN, J_DATA, J_FIN, J_DONE };
enum { F_FIN=1, F_SYN=2, F_RST=4, F_PUSH=8, F_ACK=16 };
typedef struct {
    int state;
    IP local, remote;
    uint16_t port, peer, mss;
    uint8_t mac[6], *out;
    unsigned cap, used, mode;
    uint32_t una, next, rx;
    bool remote_fin, complete;
    const char *error;
} Job;
typedef struct {
    Job j;
    uint64_t start,due;
    unsigned flags,sz,attempt,len;
    bool sent;
    uint8_t request[536];
} Client;
static Client clients[INET_CLIENTS+1] __attribute__((section(".data")))={0};
static unsigned selected __attribute__((section(".data")))=0;
#define job (clients[selected].j)

static uint32_t salt77 __attribute__((section(".data")))=0;
static uint8_t packet77[8193] __attribute__((section(".data")))={0};
static char summary77[129] __attribute__((section(".data")))={0};

/* Jitter for temporary ports and IDs, not a cryptographic RNG. */
static uint32_t jitter77(void)
{
    uint32_t lo,hi;
    __asm__ volatile("rdtsc":"=a"(lo),"=d"(hi));
    salt77+=0x9e3779b9u;
    uint32_t x=lo^hi^salt77^(uint32_t)timer_ticks()^L.ip;
    x^=x>>16;x*=0x7feb352du;x^=x>>15;x*=0x846ca68bu;
    return x^(x>>16);
}
static void wait77(void)
{
    net_poll();
#ifndef NULLOS_77_TEST
    if(job.state!=J_DONE) __asm__ volatile("hlt" ::: "memory");
#endif
}
static unsigned pseudo77(unsigned proto,unsigned n)
{
    return (job.local>>16)+(job.local&65535u)+(job.remote>>16)+
           (job.remote&65535u)+proto+n;
}
static void finish77(const char *why)
{
    job.error=why;
    job.state=J_DONE;
}
static const char *release77(unsigned *used)
{
    const char *err=job.error;
    *used=err?0:job.used;
    job=(Job){0};
    return err;
}
static const char *route77(IP dst,uint16_t port,uint8_t *out,unsigned cap,unsigned *used)
{
    if(!used || !out || !cap || !port) return "Invalid endpoint or buffer.";
    *used=0;
    if(job.state!=J_IDLE) return "Network client busy.";
    net_poll();
    if(!eth_link() || !L.ip) return "No link or lease. Try ast net test.";
    if(!unicast(dst) || dst==L.ip || dst==(L.ip|~L.mask) ||
       (L.mask!=0xffffffffu && dst==(L.ip&L.mask))) return "Invalid destination.";
    IP via=hop(dst),local=L.ip;
    if(!via) return "No IPv4 route.";
    const uint8_t *mac=lookup(dst);
    for(unsigned i=0;i<3 && !mac;i++){
        arp_send(via,0);
        uint64_t start=timer_ticks();
        while(!mac && timer_ticks()-start<100){
            wait77();
            if(!eth_link() || L.ip!=local || hop(dst)!=via) return "Link or route changed.";
            mac=lookup(dst);
        }
    }
    if(!mac) return "ARP timeout.";
    job=(Job){.remote=dst,.local=local,.peer=port,.port=49152+(jitter77()&16383),
              .cap=cap,.out=out,.mss=536};
    for(;;){
        bool conflict=false;
        for(unsigned i=0;i<=INET_CLIENTS;i++)
            if(i!=selected && clients[i].j.port==job.port) conflict=true;
        if(!conflict) break;
        job.port=49152+((job.port+1)&16383);
    }
    for(unsigned i=0;i<6;i++) job.mac[i]=mac[i];
    return 0;
}
static bool tx77(unsigned flags,uint32_t seq,const uint8_t *data,unsigned n)
{
    unsigned h=(flags&F_SYN)?24:20;
    uint8_t *p=ipv4(job.mac,job.local,job.remote,6,h+n);
    w16(p,job.port);w16(p+2,job.peer);w32(p+4,seq);
    if(flags&F_ACK) w32(p+8,job.rx);
    p[12]=(uint8_t)(h<<2);p[13]=flags;
    w16(p+14,4096);
    if(h==24){p[20]=2;p[21]=4;w16(p+22,1200);}
    for(unsigned i=0;i<n;i++) p[h+i]=data[i];
    w16(p+16,check(p,h+n,pseudo77(6,h+n)));
    return send_frame(34+h+n);
}
static void tcp_in77(const uint8_t *p,unsigned n)
{
    if(n<20 || check(p,n,pseudo77(6,n))) return;
    unsigned h=(p[12]>>4)*4, f=p[13];
    if(h<20 || h>n) return;
    uint32_t seq=g32(p+4),ack=g32(p+8);
    if(job.state==J_SYN){
        if(!(f&F_ACK) || ack!=job.next) return;
        if(f&F_RST){finish77("Connection refused.");return;}
        if(!(f&F_SYN) || (f&F_FIN) || !g16(p+14)) return;
        for(unsigned k=20;k<h;){
            unsigned type=p[k++];
            if(!type) break;
            if(type==1) continue;
            if(k>=h || p[k]<2 || p[k]-1u>h-k) return;
            if(type==2 && p[k]==4 && g16(p+k+1)<job.mss)
                job.mss=g16(p+k+1);
            k+=p[k]-1;
        }
        if(job.mss>g16(p+14)) job.mss=g16(p+14);
        job.rx=seq+1;job.una=ack;job.state=J_DATA;
        if(!tx77(F_ACK,job.next,0,0)) finish77("TCP ACK failed.");
        return;
    }
    if(f&F_RST){
        if(seq==job.rx) finish77(job.complete?0:"Peer reset TCP.");
        return;
    }
    if(!(f&F_ACK)) return;
    if((f&F_SYN) || seq!=job.rx || ack-job.una>job.next-job.una){
        (void)tx77(F_ACK,job.next,0,0);
        return;
    }
    job.una=ack;
    unsigned size=n-h;
    if(!size && !(f&F_FIN)) return;
    if(job.remote_fin){(void)tx77(F_ACK,job.next,0,0);return;}
    if(!job.complete){
        for(unsigned i=0;i<size;i++){
            if(job.used==job.cap){finish77("TCP response too large.");return;}
            job.out[job.used++]=p[h+i];
            unsigned j=job.used;
            if(job.mode==1 && j>=4 && g32(job.out+j-4)==0x0d0a0d0au) job.complete=true;
            if(job.mode==2 && j>=2 && j==2u+g16(job.out)) job.complete=true;
            if(job.complete) break;
        }
    }
    job.rx+=size;
    if(f&F_FIN){job.rx++;job.remote_fin=true;}
    if(!tx77(F_ACK,job.next,0,0)) finish77("TCP ACK failed.");
}
static void deliver77(IP src,IP dst,unsigned proto,const uint8_t *p,unsigned n)
{
    if(job.state==J_IDLE || job.state==J_DONE || n<8 ||
       src!=job.remote || dst!=job.local || dst!=L.ip ||
       g16(p)!=job.peer || g16(p+2)!=job.port) return;
    if(job.state!=J_UDP){
        if(proto==6) tcp_in77(p,n);
        return;
    }
    if(proto!=17 || g16(p+4)!=n ||
       (g16(p+6) && check(p,n,pseudo77(17,n)))) return;
    if(job.mode==2 && (n<20 || g16(p+8)!=job.rx || !(p[10]&128))) return;
    if(n-8>job.cap){finish77("UDP response too large.");return;}
    job.used=n-8;
    for(unsigned i=0;i<job.used;i++) job.out[i]=p[8+i];
    finish77(0);
}
static void input77(IP src,IP dst,unsigned proto,const uint8_t *p,unsigned n)
{
    unsigned saved=selected;
    for(selected=0;selected<=INET_CLIENTS;selected++)
        deliver77(src,dst,proto,p,n);
    selected=saved;
}
static const char *udp77(IP dst,uint16_t port,const uint8_t *q,unsigned n,
                         uint8_t *out,unsigned cap,unsigned *used,bool dns)
{
    if(used) *used=0;
    if(!q || !n || n>1472) return "Invalid UDP request.";
    const char *err=route77(dst,port,out,cap,used);
    if(err) return err;
    job.state=J_UDP;
    if(dns){job.mode=2;job.rx=g16(q);}
    for(unsigned i=0;i<(dns?3u:1u) && job.state!=J_DONE;i++){
        uint8_t *p=ipv4(job.mac,job.local,dst,17,n+8);
        w16(p,job.port);w16(p+2,port);w16(p+4,n+8);
        for(unsigned j=0;j<n;j++) p[8+j]=q[j];
        uint16_t sum=check(p,n+8,pseudo77(17,n+8));
        w16(p+6,sum?sum:65535);
        if(!send_frame(42+n)){finish77("UDP send failed.");break;}
        uint64_t start=timer_ticks();
        while(job.state!=J_DONE && timer_ticks()-start<200){
            wait77();
            if(!eth_link() || job.local!=L.ip) finish77("Link or lease changed.");
        }
    }
    if(job.state!=J_DONE) finish77("UDP reply timeout.");
    return release77(used);
}
const char *inet_udp_exchange(IP dst,uint16_t port,const uint8_t *q,unsigned n,
                             uint8_t *out,unsigned cap,unsigned *used)
{
    return udp77(dst,port,q,n,out,cap,used,false);
}
/* One short request, no pipelining. Duplicate/out-of-order data is re-ACKed. */
static void advance78(void)
{
    Client *x=&clients[selected];
    if(job.state==J_IDLE || job.state==J_DONE || job.state==J_UDP) return;
    uint64_t now=timer_ticks();
    if(!net4.up || !eth_link() || job.local!=L.ip){
        finish77("Link or lease changed.");return;
    }
    if(job.state==J_DATA && !x->sent){
        if(x->len>job.mss){finish77("Request exceeds peer MSS.");return;}
        x->flags=F_ACK|F_PUSH;x->sz=x->len;x->sent=true;
        x->attempt=0;x->due=now;job.next+=x->len;
    }
    if(job.state==J_DATA && job.una==job.next && (job.remote_fin || job.complete)){
        job.state=J_FIN;x->flags=F_FIN|F_ACK;x->sz=0;
        x->attempt=0;x->due=now;job.next++;
    }
    if(job.state==J_FIN && job.una==job.next &&
       (job.remote_fin || (job.complete && now>=x->due))){finish77(0);return;}
    if(now-x->start>=2400 || (job.una!=job.next && now>=x->due && x->attempt>=4)){
        finish77(job.complete?0:"TCP timeout.");return;
    }
    if(job.una!=job.next && now>=x->due){
        unsigned left=x->sz?(unsigned)(job.next-job.una):0;
        if(!tx77(x->flags,job.una,x->request+x->sz-left,left)){
            finish77("TCP transmit failed.");return;
        }
        x->due=now+(100u<<x->attempt++);
    }
}
static const char *start78(IP dst,uint16_t port,const uint8_t *q,unsigned n,
                           uint8_t *out,unsigned cap,unsigned mode)
{
    if(!q || !n || n>536) return "TCP request must be 1-536 bytes.";
    unsigned ignored;
    const char *err=route77(dst,port,out,cap,&ignored);
    if(err) return err;
    Client *x=&clients[selected];
    x->len=n;x->flags=F_SYN;x->sz=x->attempt=0;x->sent=false;
    x->start=x->due=timer_ticks();
    for(unsigned i=0;i<n;i++) x->request[i]=q[i];
    job.mode=mode;job.state=J_SYN;job.una=jitter77();job.next=job.una+1;
    advance78();
    return 0;
}
const char *socket_start(unsigned slot,IP dst,uint16_t port,const uint8_t *q,
                         unsigned n,uint8_t *out,unsigned cap)
{
    if(slot>=INET_CLIENTS) return "Invalid socket.";
    selected=slot+1;
    const char *why=start78(dst,port,q,n,out,cap,0);
    selected=0;
    return why;
}
void socket_pump(void)
{
    net_poll();
    for(selected=1;selected<=INET_CLIENTS;selected++) advance78();
    selected=0;
}
bool socket_done(unsigned slot,unsigned *received,const char **error)
{
    *received=0;*error="Socket not active.";
    if(slot>=INET_CLIENTS) return true;
    Job *j=&clients[slot+1].j;
    if(j->state==J_IDLE) return true;
    *received=j->used;*error=j->error;
    return j->state==J_DONE;
}
void socket_close(unsigned slot)
{
    if(slot>=INET_CLIENTS) return;
    selected=slot+1;
    if((job.state==J_DATA || job.state==J_FIN) && job.local==L.ip && eth_link())
        (void)tx77(F_RST|F_ACK,job.next,0,0);
    job=(Job){0};selected=0;
}
unsigned socket_count(void)
{
    unsigned count=0;
    for(unsigned i=1;i<=INET_CLIENTS;i++) count+=clients[i].j.state!=J_IDLE;
    return count;
}
static const char *tcp77(IP dst,uint16_t port,const uint8_t *q,unsigned n,
                         uint8_t *out,unsigned cap,unsigned *used,unsigned mode)
{
    if(!used) return "Invalid size pointer.";
    *used=0;
    const char *err=start78(dst,port,q,n,out,cap,mode);
    if(err) return err;
    while(job.state!=J_DONE){wait77();advance78();}
    return release77(used);
}
const char *inet_tcp_exchange(IP dst,uint16_t port,const uint8_t *q,unsigned n,
                             uint8_t *out,unsigned cap,unsigned *used)
{
    return tcp77(dst,port,q,n,out,cap,used,0);
}

/* Name resolution: one A question; up to eight CNAME steps. */
static char lower77(unsigned c){return (char)((c>='A' && c<='Z')?c+32:c);}
static bool label77(unsigned c)
{
    return (c>='a' && c<='z') || (c>='A' && c<='Z') || (c>='0' && c<='9') || c=='-';
}
static bool equal77(const char *a,const char *b)
{
    while(*a && *a==*b){a++;b++;}
    return *a==*b;
}
static bool host77(const char *s0,char *out)
{
    if(!s0 || !*s0) return false;
    unsigned n=0,k=0;
    for(;*s0;s0++){
        unsigned c=(uint8_t)*s0;
        if(c=='.'){
            if(!k || out[n-1]=='-') return false;
            if(!s0[1]) break;
            k=0;
        } else if(!label77(c) || (!k && c=='-') || ++k>63) return false;
        if(n>=253) return false;
        out[n++]=lower77(c);
    }
    out[n]=0;
    return k && out[n-1]!='-';
}
static bool literal77(const char *p,IP *a)
{
    IP v=0;
    for(unsigned i=0;i<4;i++){
        unsigned b=0,k=0;
        while(*p>='0' && *p<='9'){
            if(++k>3) return false;
            b=b*10+(*p++-'0');
        }
        if(!k || b>255 || (i<3 && *p++!='.')) return false;
        v=(v<<8)|b;
    }
    if(*p || !unicast(v)) return false;
    *a=v;return true;
}
/* Decode compressed names without recursion, forward pointers, or unchecked skips. */
static bool name77(const uint8_t *buf,unsigned n,unsigned *pos,char *out)
{
    unsigned off=*pos,used=0,jumps=0;
    while(off<n){
        unsigned k=buf[off++];
        if(!k){
            if(!jumps) *pos=off;
            out[used]=0;
            return true;
        }
        if((k&192)==192){
            if(off>=n || jumps>=16) return false;
            unsigned to=((k&63)<<8)|buf[off];
            if(to<12 || to>=off-1) return false;
            if(!jumps++) *pos=off+1;
            off=to;
            continue;
        }
        if(k>63 || k>n-off || used+(used?1:0)+k>253) return false;
        if(used) out[used++]='.';
        while(k--){
            unsigned c=buf[off++];
            if(!label77(c)) return false;
            out[used++]=lower77(c);
        }
    }
    return false;
}
static const char follow77[]="DNS alias missing IPv4 answer.";
static const char *answer77(const uint8_t *buf,unsigned n,unsigned id,
                            char *wanted,IP *value,bool *truncated)
{
    *truncated=false;
    if(n<12 || g16(buf)!=id || (g16(buf+2)&0xf800)!=0x8000 || g16(buf+4)!=1)
        return "Bad DNS response.";
    unsigned pos=12;
    char owner[254];
    if(!name77(buf,n,&pos,owner) || !equal77(owner,wanted) ||
       n-pos<4 || g32(buf+pos)!=0x00010001u) return "DNS question mismatch.";
    if(buf[2]&2){*truncated=true;return "Truncated DNS response.";}
    if((buf[3]&15)==3) return "DNS: name not found.";
    if(buf[3]&15) return "DNS server returned an error.";
    unsigned count=g16(buf+6),first=pos+4;
    if(count>128) return "Too many DNS answers.";
    for(unsigned depth=0;depth<9;depth++){
        bool alias=false;
        pos=first;
        for(unsigned i=0;i<count;i++){
            if(!name77(buf,n,&pos,owner) || n-pos<10) return "Malformed DNS record.";
            unsigned type=g16(buf+pos),cl=g16(buf+pos+2),size=g16(buf+pos+8);
            pos+=10;
            if(size>n-pos) return "Malformed DNS size.";
            if(cl==1 && equal77(owner,wanted)){
                if(type==1 && size==4){
                    IP ip=g32(buf+pos);
                    if(!unicast(ip)) return "No usable unicast address.";
                    *value=ip;return 0;
                }
                if(type==5){
                    unsigned end=pos+size;
                    if(!name77(buf,n,&pos,wanted) || !*wanted || pos!=end) return "Invalid DNS alias.";
                    alias=true;break;
                }
            }
            pos+=size;
        }
        if(!alias) return depth?follow77:"No IPv4 answer.";
    }
    return "DNS alias chain too long.";
}
const char *inet_resolve(const char *host,IP *address)
{
    char name[254];
    if(address) *address=0;
    if(!address || !host77(host,name)) return "Use a hostname or IPv4 address.";
    if(literal77(name,address)) return 0;
    bool numeric=true;
    for(unsigned i=0;name[i];i++)
        if(name[i]!='.' && (name[i]<'0' || name[i]>'9')) numeric=false;
    if(numeric) return "Invalid IPv4 address.";
    net_poll();
    if(!L.ip) return "No DHCP lease. Run ast net test.";
    IP dns=L.dns;
    if(!unicast(dns)) return "No DNS server in DHCP lease.";
    for(unsigned retry=0;retry<3;retry++){
        uint8_t request[274]={0},*q=request+2;
        unsigned id=jitter77()&65535u;
        w16(q,id);q[2]=1;q[5]=1;
        unsigned pos=12;
        for(unsigned i=0;name[i];){
            unsigned start=pos++;
            while(name[i] && name[i]!='.') q[pos++]=name[i++];
            q[start]=(uint8_t)(pos-start-1);
            if(name[i]) i++;
        }
        q[pos++]=0;w32(q+pos,0x00010001u);pos+=4;
        unsigned n=0;
        const char *err=udp77(dns,53,q,pos,packet77,1472,&n,true);
        bool tc=false;
        if(err) return err;
        err=answer77(packet77,n,id,name,address,&tc);
        if(!tc){
            if(err==follow77) continue;
            return err;
        }
        w16(request,pos);
        err=tcp77(dns,53,request,pos+2,packet77,sizeof packet77,&n,2);
        if(err) return err;
        if(n<14 || g16(packet77)!=n-2) return "Incomplete DNS over TCP.";
        err=answer77(packet77+2,n-2,id,name,address,&tc);
        if(err!=follow77) return err;
    }
    return follow77;
}

/* HEAD only. No redirects, passwords, cookies, URL paths or response bodies. */
const char *inet_http_head(const char *host,IP *remote,const char **summary)
{
    char name[254];
    if(remote) *remote=0;
    if(!remote || !summary || !host77(host,name)) return "Usage: http HOST";
    *summary=0;
    const char *err=inet_resolve(name,remote);
    if(err) return err;
    uint8_t q[400];unsigned n=0,got=0;
    const char *parts[]={"HEAD / HTTP/1.1\r\nHost: ",name,"\r\nConnection: close\r\nUser-Agent: NullOS/7.7\r\n\r\n"};
    for(unsigned i=0;i<3;i++)
        for(const char *p=parts[i];*p;p++) q[n++]=(uint8_t)*p;
    err=tcp77(*remote,80,q,n,packet77,8192,&got,1);
    if(err) return err;
    const uint8_t *p=packet77;
    if(got<16 || g32(p)!=0x48545450 || p[4]!='/' || p[5]!='1' || p[6]!='.' ||
       (p[7]!='0' && p[7]!='1') || p[8]!=' ' || p[9]<'1' || p[9]>'5' ||
       p[10]<'0' || p[10]>'9' || p[11]<'0' || p[11]>'9' ||
       (p[12]!=' ' && p[12]!='\r') || g32(p+got-4)!=0x0d0a0d0au)
        return "Incomplete or invalid HTTP response.";
    unsigned i=0;
    while(i<got && i<128 && p[i]!='\r' && p[i]!='\n'){
        summary77[i]=(p[i]>=32 && p[i]<127)?(char)p[i]:'?';i++;
    }
    summary77[i]=0;*summary=summary77;
    return 0;
}

#undef job
'''

SHELL=r'''#include "../drivers/inet77.h"

/* Accept hostnames, never raw URLs, header text or credentials. */
static void inet_cmd77(struct vga_console *c,bool http,const char *host)
{
    if(!*host){print_line(c,http?"Usage: http HOST":"Usage: nslookup HOST");return;}
    IP remote=0;
    const char *status_line=0;
    const char *err=http?inet_http_head(host,&remote,&status_line):inet_resolve(host,&remote);
    if(remote){
        vga_write(c,host);
        vga_write(c," -> ");
        ip_print(c,remote);
        vga_putc(c,'\n');
    }
    if(err){
        vga_write(c,(http && remote)?"TCP/HTTP: ":"Lookup: ");
        print_line(c,err);
    }else if(http){
        vga_write(c,"TCP 80: ");
        print_line(c,status_line);
    }
}
'''

TEST=r'''#define NULLOS_77_TEST 1
/* Host-only Ethernet fixture: no NIC, VM, Internet, or sockets. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "kernel/drivers/dhcp.c"

static uint64_t ticks;
static uint8_t hw[6]={8,0,39,10,20,30},peer77[6]={2,3,4,5,6,7};
static uint8_t frames[16][1514];
static unsigned sizes[16],in77,out77;
static unsigned drop77,trunc77,mal77,reset77,stall77,syns77,alias77;
static const IP testip=0xc0000201;
uint64_t timer_ticks(void){return ticks++;}
bool eth_link(void){return true;}
const uint8_t *eth_mac(void){return hw;}
void eth_stop(void){}
const char *eth_up(void){return 0;}
static uint8_t *queue77(unsigned n){
    assert(n<=1514 && in77-out77<16);
    unsigned i=in77++%16; sizes[i]=n; memset(frames[i],0,n);
    memcpy(frames[i],hw,6);memcpy(frames[i]+6,peer77,6);return frames[i];
}
unsigned eth_recv(uint8_t *out,unsigned capacity){
    if(in77==out77) return 0;
    unsigned i=out77++%16;
    assert(sizes[i]<=capacity);
    memcpy(out,frames[i],sizes[i]);return sizes[i];
}
static unsigned ps(const uint8_t *h,unsigned len){
    unsigned v=len+h[9];
    for(unsigned i=12;i<20;i+=2) v+=(unsigned)h[i]*256+h[i+1];
    return v;
}
static void reply77(const uint8_t *f,const uint8_t *data,unsigned n,unsigned flags,IP seq,IP ack){
    bool tcp=f[23]==6;
    unsigned hdr=tcp?20:8;
    uint8_t *r=queue77(34+hdr+n),*h=r+14,*p=h+20;
    w16(r+12,0x800);h[0]=0x45;w16(h+2,20+hdr+n);h[8]=42;h[9]=f[23];
    memcpy(h+12,f+30,4);memcpy(h+16,f+26,4);w16(h+10,check(h,20,0));
    w16(p,g16(f+36));w16(p+2,g16(f+34));
    if(tcp){
        w32(p+4,seq);w32(p+8,ack);p[12]=80;p[13]=flags;w16(p+14,4096);
    }else w16(p+4,n+8);
    if(n) memcpy(p+hdr,data,n);
    w16(p+(tcp?16:6),check(p,hdr+n,ps(h,hdr+n)));
}
static unsigned dns_reply77(uint8_t *a,const uint8_t *q,unsigned n){
    assert(n>=17 && n<280);
    memcpy(a,q,n);a[2]=0x81;a[3]=0x80;w16(a+6,2);
    uint8_t cn[]={0xc0,12,0,5,0,1,0,0,0,30,0,4,1,'x',0xc0,12};
    uint8_t rr[]={0xc0,0,0,1,0,1,0,0,0,30,0,4,192,0,2,1};
    w16(rr,0xc000|(n+12));memcpy(a+n,cn,sizeof cn);n+=sizeof cn;
    memcpy(a+n,rr,sizeof rr);
    if(alias77){alias77=0;w16(a+6,1);return n;}
    if(mal77) w16(a+n,0xc000|n);
    return n+sizeof rr;
}
bool eth_send(const uint8_t *f,unsigned n){
    if(g16(f+12)==0x806){
        assert(n>=42);
        if(g16(f+20)==1){
            uint8_t *r=queue77(60);
            memcpy(r+12,f+12,10);w16(r+20,2);memcpy(r+22,peer77,6);
            memcpy(r+28,f+38,4);memcpy(r+32,hw,6);memcpy(r+38,f+28,4);
        }
        return true;
    }
    const uint8_t *p=f+34;
    assert(n>=42 && n<=1514 && !check(f+14,20,0));
    assert(!check(p,n-34,ps(f+14,n-34)));
    if(stall77) return true;
    uint8_t b[512];
    if(f[23]==17){
        if(g16(p+2)!=53){reply77(f,p+8,n-42,0,0,0);return true;}
        unsigned len=dns_reply77(b,p+8,n-42);
        b[0]^=1;reply77(f,b,len,0,0,0);b[0]^=1; /* Wrong transaction. */
        if(trunc77) b[2]|=2;
        reply77(f,b,len,0,0,0);return true;
    }
    assert(f[23]==6);
    unsigned h=(p[12]>>4)*4,sz=n-34-h;
    IP seq=g32(p+8),ack=g32(p+4);
    if(p[13]&2){
        syns77++;
        if(drop77){drop77--;return true;}
        reply77(f,NULL,0,reset77?20:18,0xfffffff0u,ack+1);
    }else if(sz){
        if(g16(p+2)==53){
            assert(sz>=2 && g16(p+h)==sz-2);
            unsigned len=dns_reply77(b+2,p+h+2,sz-2);
            w16(b,len);reply77(f,b,len+2,25,seq,ack+sz);
        }else{
            static const uint8_t msg[]="HTTP/1.1 200 OK\r\nContent-Length: 32\r\n\r\n";
            assert(sz>=15 && !memcmp(p+h,"HEAD / HTTP/1.1",15));
            reply77(f,msg,11,24,seq,ack+sz);
            reply77(f,msg,11,24,seq,ack+sz);
            reply77(f,msg+11,sizeof msg-12,25,seq+11,ack+sz);
        }
    }else if(p[13]&1) reply77(f,NULL,0,16,seq,ack+1);
    return true;
}
int main(void){
    net4.up=true;L.ip=0x0a00020f;L.mask=0xffffff00;L.gw=0x0a000202;L.dns=0x0a000203;
    s.phase=BOUND;s.renew=s.rebind=net4.expires=UINT64_MAX;
    IP a=0;const char *str=0;
    uint8_t buf[20];unsigned n=0;
    assert(!inet_udp_exchange(testip,9000,(const uint8_t *)"odd",3,buf,sizeof buf,&n));
    assert(n==3 && !memcmp(buf,"odd",3));
    assert(inet_udp_exchange(testip,9000,(const uint8_t *)"odd",3,buf,1,&n) && !n);
    puts("PASS: ARP, routed UDP, checksum and buffer limit");
    assert(!inet_resolve("Example.com.",&a) && a==testip);
    alias77=1;assert(!inet_resolve("example.com",&a) && a==testip);
    mal77=1;assert(inet_resolve("example.com",&a));mal77=0;
    assert(inet_resolve("invalid..test",&a));
    assert(inet_http_head("example.com\r\nX: injected",&a,&str));
    puts("PASS: DNS transaction matching, compressed CNAME, malformed names");
    trunc77=1;assert(!inet_resolve("example.com",&a) && a==testip);trunc77=0;
    puts("PASS: DNS truncation and TCP fallback");
    syns77=0;drop77=1;
    assert(!inet_http_head("example.com",&a,&str));
    assert(syns77==2 && !strcmp(str,"HTTP/1.1 200 OK"));
    puts("PASS: TCP retry, duplicate data, sequence wrap, HTTP HEAD, FIN");
    reset77=1;assert(inet_http_head("192.0.2.1",&a,&str));reset77=0;
    stall77=1;assert(inet_resolve("example.com",&a));assert(inet_http_head("192.0.2.1",&a,&str));
    stall77=0;assert(!inet_http_head("example.com",&a,&str));
    puts("PASS: reset, timeouts and recovery");
    static const uint8_t q[]="HEAD / HTTP/1.1\r\n\r\n";
    uint8_t r[3][128];
    drop77=1;
    for(unsigned i=0;i<3;i++)
        assert(!socket_start(i,testip,80,q,sizeof q-1,r[i],128));
    assert(socket_count()==3 && socket_start(0,testip,80,q,15,buf,20));
    assert(socket_start(3,testip,80,q,15,buf,20));
    for(unsigned i=0;i<3000 && !socket_done(0,&n,&str);i++) socket_pump();
    for(unsigned i=0;i<3;i++){
        assert(socket_done(i,&n,&str) && !str && n>15 && !memcmp(r[i],"HTTP/1.1 200 OK",15));
        socket_close(i);
    }
    assert(!socket_count());
    assert(!socket_start(0,testip,80,q,15,buf,20));
    net4.up=false;socket_pump();net4.up=true;
    assert(socket_done(0,&n,&str) && str);
    socket_close(0);
    puts("PASS: three concurrent TCP clients, lost SYN, capacity, link loss, cleanup");
    return 0;
}
'''

SHA=r'''
/* General SHA-256, independent of the HMAC-specific finish() above. */
void sha713(const uint8_t *p,unsigned size,uint8_t out[32])
{
    uint64_t bits=(uint64_t)size*8;
    uint32_t state[8];
    uint8_t tail[128]={0};
    sha_init(state);
    while(size>=64){sha_block(state,p);p+=64;size-=64;}
    for(unsigned i=0;i<size;i++) tail[i]=p[i];
    tail[size]=0x80;
    unsigned n=size<56?64:128;
    for(unsigned i=0;i<8;i++) tail[n-1-i]=(uint8_t)(bits>>(8*i));
    sha_block(state,tail);
    if(n==128) sha_block(state,tail+64);
    for(unsigned i=0;i<32;i++) out[i]=(uint8_t)(state[i/4]>>(24-8*(i%4)));
}
'''

RC=r'''#include "release.h"
#include "release_key.h"
#include "crypto.h"

/* Only public-key verification. RSA-2048, exponent 65537, fixed PKCS#1
 * v1.5 SHA256 encoding. Not constant time; never use for private operations. */
typedef struct { uint32_t word[64]; } Big713;
static int compare713(const Big713 *a,const Big713 *b)
{
    for(int i=63;i>=0;i--)
        if(a->word[i]!=b->word[i]) return a->word[i]>b->word[i]?1:-1;
    return 0;
}
static void add713(Big713 *a,const Big713 *b,const Big713 *mod)
{
    uint64_t v=0;
    for(unsigned i=0;i<64;i++){
        v+=a->word[i];v+=b->word[i];
        a->word[i]=(uint32_t)v;v>>=32;
    }
    if(v || compare713(a,mod)>=0){
        uint64_t borrow=0;
        for(unsigned i=0;i<64;i++){
            uint64_t t=(uint64_t)a->word[i]-mod->word[i]-borrow;
            a->word[i]=(uint32_t)t;borrow=t>>63;
        }
    }
}
static void mul713(Big713 *a,const Big713 *b,const Big713 *mod)
{
    Big713 result={{0}};
    for(int i=2047;i>=0;i--){
        add713(&result,&result,mod);
        if((b->word[i/32]>>(i%32))&1u) add713(&result,a,mod);
    }
    *a=result;
}
static bool signed713(const uint8_t *data,unsigned len)
{
    Big713 key,sig;
    for(unsigned i=0;i<64;i++){
        key.word[63-i]=be713(modulus713+4*i);
        sig.word[63-i]=be713(data+len+4*i);
    }
    if(compare713(&sig,&key)>=0) return false;
    Big713 result=sig;
    for(unsigned i=0;i<16;i++) mul713(&result,&result,&key);
    mul713(&result,&sig,&key);
    static const uint8_t prefix[]={0x30,0x31,0x30,0x0d,6,9,0x60,0x86,0x48,1,0x65,3,4,2,1,5,0,4,32};
    uint8_t encoded[256]={0,1};
    for(unsigned i=2;i<204;i++) encoded[i]=255;
    for(unsigned i=0;i<sizeof prefix;i++) encoded[205+i]=prefix[i];
    sha713(data,len,encoded+224);
    for(unsigned i=0;i<64;i++)
        if(result.word[63-i]!=be713(encoded+4*i)) return false;
    return true;
}
static bool valid713(const uint8_t *r)
{
    bool ended=false;
    if(r[0]<'a' || r[0]>'z' || r[23] || !be713(r+24)) return false;
    for(unsigned i=0;i<24;i++){
        uint8_t c=r[i];
        if(!c){ended=true;continue;}
        if(ended || !((c>='a' && c<='z') || (c>='0' && c<='9') || c=='-')) return false;
    }
    unsigned size=be713(r+28);
    return size && size<=(crypto_equal(r,(const uint8_t *)"system",7)?134217728u:ITEM_MAX);
}
bool catalog_ok(const uint8_t *data,unsigned n)
{
    if(n<328 || n>CAT_MAX || (n-264)%64 || be713(data)!=0x4e554c37 ||
       !be713(data+4) || !signed713(data,n-256)) return false;
    for(unsigned i=8;i<n-256;i+=64){
        if(!valid713(data+i)) return false;
        for(unsigned j=8;j<i;j+=64) if(crypto_equal(data+i,data+j,24)) return false;
    }
    return true;
}
bool payload_ok(const uint8_t *row,const uint8_t *data,unsigned n)
{
    uint8_t digest[32];
    if(!n || n!=be713(row+28)) return false;
    sha713(data,n,digest);
    return crypto_equal(digest,row+32,32);
}
'''

RH=r'''#pragma once
#include <stdint.h>
#include <stdbool.h>
enum {CAT_MAX=8+16*64+256, ITEM_MAX=32768};
void sha713(const uint8_t *,unsigned,uint8_t [32]);
bool catalog_ok(const uint8_t *data,unsigned n);
bool payload_ok(const uint8_t *row,const uint8_t *data,unsigned n);
static inline unsigned be713(const uint8_t *p)
{
    return (unsigned)p[0]<<24 | (unsigned)p[1]<<16 | (unsigned)p[2]<<8 | p[3];
}
'''

REPO=r'''/* The VirtualBox relay is a transport, not the signing authority.
 * No commands from the relay or package payload are ever executed. */
#include "../security/release.h"
#define INDEX713 "/var/lib/ast-index"
#define HOST713 0x0a000202u
#define PORT713 4713
static uint8_t index713[CAT_MAX] __attribute__((section(".data")))={0};
static uint8_t bytes713[ITEM_MAX+4] __attribute__((section(".data")))={0};

static bool fail713(struct vga_console *c,const char *why)
{
    vga_write(c,"ast: ");print_line(c,why);
    return false;
}
static bool fetch713(struct vga_console *c,const char *request,unsigned limit,
                     unsigned *size,bool progress)
{
    if(socket_count()) return fail713(c,"TCP clients busy.");
    const char *err=socket_start(0,HOST713,PORT713,(const uint8_t *)request,
                                  length(request),bytes713,limit+4);
    if(err) return fail713(c,err);
    unsigned received=0,next=25;
    if(progress) print_line(c,"Download: 0%");
    for(;;){
        socket_pump();
        bool done=socket_done(0,&received,&err);
        if(received>=4 && progress){
            unsigned total=be713(bytes713);
            if(!total || total>limit){err="Relay refused request or invalid length.";break;}
            while(next<100 && (received-4)*100>=total*next){
                number(c,next);print_line(c,"%");next+=25;
            }
        }
        if(done) break;
#ifndef NULLOS_77_TEST
        __asm__ volatile("hlt" ::: "memory");
#endif
    }
    socket_close(0);
    if(err) return fail713(c,err);
    if(received<=4 || received-4!=be713(bytes713))
        return fail713(c,"Relay denied request or incomplete response. Check host log.");
    *size=received-4;
    return true;
}
static void parallel713(struct vga_console *c)
{
    if(socket_count()){fail713(c,"TCP clients busy.");return;}
    uint8_t buf[INET_CLIENTS][8];
    unsigned open=0;
    const char *why=0;
    for(;open<INET_CLIENTS;open++){
        why=socket_start(open,HOST713,PORT713,(const uint8_t *)"PING\n",5,buf[open],8);
        if(why) break;
    }
    while(!why){
        socket_pump();
        unsigned done=0;
        for(unsigned i=0;i<open;i++){
            unsigned n;
            if(!socket_done(i,&n,&why)) continue;
            if(why) break;
            if(n!=8 || be713(buf[i])!=4 || be713(buf[i]+4)!=0x504f4e47){
                why="Invalid relay reply.";break;
            }
            ++done;
        }
        if(why || done==open) break;
#ifndef NULLOS_77_TEST
        __asm__ volatile("hlt" ::: "memory");
#endif
    }
    while(open) socket_close(--open);
    if(why) fail713(c,why);
    else print_line(c,"3/3 TCP clients received PONG.");
}
static bool store713(struct vga_console *c,const char *path,const void *data,unsigned size)
{
    struct nullfs_entry e;
    if(nullfs_lookup(path,&e)){
        if(e.type!=NULLFS_FILE) return fail713(c,"Destination is not a file.");
    }else if(!nullfs_create_entry(path,NULLFS_FILE,0))
        return fail713(c,"Cannot create NullFS file.");
    if(!nullfs_write_file(path,data,size)) return fail713(c,"NullFS write failed.");
    return true;
}
static bool catalog713(struct vga_console *c,unsigned *end,bool refresh)
{
    struct nullfs_entry e;
    uint32_t n=0;
    if(nullfs_lookup(INDEX713,&e)){
        if(!nullfs_read_file(INDEX713,index713,CAT_MAX,&n) || !catalog_ok(index713,n))
            return fail713(c,"Broken catalog. Restore the saved index from backup.");
    }
    if(refresh){
        unsigned len;
        if(!fetch713(c,"INDEX\n",CAT_MAX,&len,false)) return false;
        uint8_t *b=bytes713+4;
        if(!catalog_ok(b,len)) return fail713(c,"Invalid catalog or signature.");
        unsigned serial=be713(b+4);
        if(n && (serial<be713(index713+4) || (serial==be713(index713+4) &&
           (n!=len || !crypto_equal(b,index713,len)))))
            return fail713(c,"Rollback or conflicting release rejected.");
        if(!n || serial!=be713(index713+4)){
            if(!store713(c,INDEX713,b,len)) return false;
            if(!nullfs_read_file(INDEX713,index713,CAT_MAX,&n) ||
               n!=len || !crypto_equal(index713,b,n)) return fail713(c,"Catalog readback failed.");
        }
        metric(c,"Signed catalog verified. Release: ",serial);
    }
    if(!n) return fail713(c,"Run ast update first.");
    *end=n-256;
    return true;
}
static void package713(struct vga_console *c,const char *name,bool install,bool search,bool iso)
{
    unsigned end;
    if(!catalog713(c,&end,iso)) return;
    unsigned matches=0;
    for(unsigned i=8;i<end;i+=64){
        const uint8_t *row=index713+i;
        const char *item=(const char *)row;
        if(equal(item,"system")!=iso || ((*name || !search) && !equal(item,name))) continue;
        ++matches;
        vga_write(c,item);vga_write(c,"  v");number(c,be713(row+24));
        metric(c,"  bytes: ",be713(row+28));
        if(iso){
            print_line(c,"Verified catalog entry. Host staging arguments:");
            vga_write(c,"stage ");number(c,be713(index713+4));vga_putc(c,' ');
            for(unsigned j=0;j<32;j++) net_hex(c,row[32+j],2);
            print_line(c,"\nUse the same source on the host. No disk changed by staging.");
            return;
        }
        if(search) continue;
        char req[32]="GET ";
        copy_string(req+4,item);copy_string(req+length(req),"\n");
        unsigned n;
        if(!fetch713(c,req,be713(row+28),&n,true)) return;
        if(!payload_ok(row,bytes713+4,n)){fail713(c,"Package checksum mismatch.");return;}
        print_line(c,"100%  SHA-256 verified.");
        char path[64];
        copy_string(path,install?"/usr/share/ast-":"/var/cache/ast-");
        copy_string(path+length(path),item);
        if(!store713(c,path,bytes713+4,n)) return;
        uint32_t count;
        if(!nullfs_read_file(path,bytes713,ITEM_MAX,&count) || !payload_ok(row,bytes713,count)){
            fail713(c,"Package readback failed.");return;
        }
        print_line(c,path);
        if(install){
            char meta[64]="/var/lib/packages/ast-";
            copy_string(meta+length(meta),item);
            char text[108]="Signed data: ";
            copy_string(text+length(text),path);
            copy_string(text+length(text),"\nVersion: ");
            unsigned v=be713(row+24),k=length(text),j=k;
            do {text[j++]=(char)('0'+v%10);v/=10;} while(v);
            for(unsigned t=0;t<(j-k)/2;t++){
                char x=text[k+t];text[k+t]=text[j-1-t];text[j-1-t]=x;
            }
            text[j++]='\n';
            if(!store713(c,meta,text,j)){
                print_line(c,"Data saved but record failed. Retry install.");return;
            }
            print_line(c,"Data package installed.");
        }
        return;
    }
    if(!matches) print_line(c,iso?"No system ISO in this release.":"No matching data package.");
}
static bool repo713(struct vga_console *c,unsigned uid,char *cmd,char *args)
{
    bool pkg=equal(cmd,"pkg"),net=equal(cmd,"net"),search=false,install=false;
    if(pkg){
        unsigned k=0;
        while(args[k] && !space(args[k])) k++;
        if(k!=6 && k!=7) return false;
        char token[8]={0};
        for(unsigned i=0;i<k;i++) token[i]=args[i];
        search=equal(token,"search");install=equal(token,"install");
        if(!search && !install) return false;
        args=split(args);
    }else if(net){
        if(equal(args,"sockets")){metric(c,"TCP clients in use (max 3): ",socket_count());return true;}
        if(!equal(args,"parallel")) return false;
    }else if(!equal(cmd,"update") && !equal(cmd,"upgrade") &&
             !equal(cmd,"get") && !equal(cmd,"https")) return false;
    if(uid){fail713(c,"Root required.");return true;}
    unsigned n;
    if(net) parallel713(c);
    else if(pkg || equal(cmd,"get")) package713(c,args,install,search,false);
    else if(*args) fail713(c,"Unexpected arguments.");
    else if(equal(cmd,"update")) (void)catalog713(c,&n,true);
    else if(equal(cmd,"upgrade")) package713(c,"system",false,false,true);
    else if(fetch713(c,"TLS\n",3,&n,false)){
        if(n==3 && crypto_equal(bytes713+4,(const uint8_t *)"TLS",3))
            print_line(c,"Host reports TLS certificate and hostname verified.");
        else fail713(c,"Invalid relay response.");
    }
    return true;
}
'''

RELAY=r'''#!/usr/bin/env python3
"""NullOS 7.13. Run this trusted copy, NOT one obtained from the repository being checked.
No args: serve the signed development catalog on Windows loopback.
serve --origin https://host/path [--mirror https://host/path]  online
serve --local DIR                                          offline
publish SERIAL INPUT_DIRECTORY OUTPUT_DIRECTORY [--iso FILE]  on signing machine
stage SERIAL SHA256 --origin https://host/path               download verified ISO
stage SERIAL SHA256 --local DIR                             test local ISO
"""
import argparse, base64, hashlib, http.client, re, socketserver, ssl, struct, subprocess
from pathlib import Path
from urllib.parse import urlsplit

MODULUS=int("@MOD@",16)
DEMO=base64.b64decode("@DEMO@")
HELLO=b"Hello from the signed NullOS 7.13 repository!\n"
KEY=Path.home()/".config"/"nullos"/"release713.pem"
LOCAL_ISO=None
PORT=4713
MAX=32768
ISO_MAX=128*1024*1024
ROW=struct.Struct(">24sII32s")
def require(ok,reason):
    if not ok: raise ValueError(reason)
def sha(data): return hashlib.sha256(data).digest()
def name_ok(name):
    return bool(re.fullmatch("[a-z][a-z0-9-]{0,22}",name))
def parse(blob):
    require(328<=len(blob)<=1288 and len(blob)%64==8 and blob[:4]==b"NUL7","invalid catalog")
    msg=blob[:-256]
    sig=int.from_bytes(blob[-256:],"big")
    require(sig<MODULUS,"invalid signature range")
    prefix=bytes.fromhex("3031300d060960864801650304020105000420")
    expected=b"\0\1"+b"\xff"*202+b"\0"+prefix+sha(msg)
    require(pow(sig,65537,MODULUS).to_bytes(256,"big")==expected,"signature mismatch")
    serial=int.from_bytes(msg[4:8],"big")
    require(serial,"serial zero")
    result={}
    for raw,v,size,digest in ROW.iter_unpack(msg[8:]):
        name=raw.rstrip(b"\0").decode("ascii")
        require(name_ok(name) and name not in result and v,"bad record")
        require(0<size<=(ISO_MAX if name=="system" else MAX),"bad length")
        result[name]=(v,size,digest)
    return serial,result

def publish(a):
    require(0<a.serial<2**32 and a.input.is_dir(),"supply positive serial and data directory")
    require(not a.output.exists(),"publish to a NEW directory")
    items={}
    for f in sorted(a.input.iterdir()):
        require(name_ok(f.name) and f.name!="system" and not f.is_symlink()
                and f.is_file() and 0<f.stat().st_size<=MAX,"bad package: "+f.name)
        items[f.name]=f.read_bytes()
    if a.iso:
        require(a.iso.is_file() and a.iso.stat().st_size<=ISO_MAX,"bad ISO size")
        data=a.iso.read_bytes()
        require(data[32769:32774]==b"CD001","not an ISO9660 image")
        items["system"]=data
    require(1<=len(items)<=16,"1 to 16 items including system")
    msg=b"NUL7"+struct.pack(">I",a.serial)
    for name,data in items.items():
        msg+=ROW.pack(name.encode(),a.serial,len(data),sha(data))
    require(KEY.is_file(),"signing key missing: "+str(KEY))
    sig=subprocess.check_output(["openssl","dgst","-sha256","-sign",str(KEY)],input=msg)
    parse(msg+sig)
    a.output.mkdir(parents=True)
    for name,data in items.items():
        (a.output/(name+".bin")).write_bytes(data)
    (a.output/"index.bin").write_bytes(msg+sig)
    print("Signed release",a.serial,"at",a.output)
    if a.iso: print("ISO SHA256",sha(items["system"]).hex())

def https(base,leaf,cap,head=False,context=None):
    u=urlsplit(base)
    require(u.scheme=="https" and u.hostname and u.username is None and
            not u.query and not u.fragment,"use an HTTPS base URL without credentials or query")
    ctx=context or ssl.create_default_context()
    require(ctx.verify_mode==ssl.CERT_REQUIRED and ctx.check_hostname,"TLS verification required")
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    conn=http.client.HTTPSConnection(u.hostname,u.port or 443,timeout=6,context=ctx)
    try:
        conn.request("HEAD" if head else "GET",u.path.rstrip("/")+"/"+leaf,
                     headers={"Connection":"close","User-Agent":"NullOS-Relay/7.13"})
        r=conn.getresponse()
        if head: return b"TLS"
        require(r.status==200,"HTTP "+str(r.status)+" (redirects disabled)")
        require(r.length is None or 0<=r.length<=cap,"response too large")
        data=r.read(cap+1)
        require(len(data)<=cap,"response too large")
        return data
    finally: conn.close()

class Repo:
    def __init__(self,a):
        self.local=a.local
        self.origin=a.origin
        require(not a.mirror or a.origin,"--mirror requires --origin")
        self.urls=[u for u in (a.origin,a.mirror) if u]
        self.index=self.read("index.bin",1288)
        self.serial,self.rows=parse(self.index)
    def read(self,leaf,cap):
        if self.local:
            p=self.local/leaf
            require(not p.is_symlink() and p.is_file() and p.stat().st_size<=cap,"bad local artifact")
            with p.open("rb") as f: data=f.read(cap+1)
            require(len(data)<=cap,"too large")
            return data
        if not self.urls:
            if leaf=="system.bin" and LOCAL_ISO:
                local=Path(__file__).resolve().parent/LOCAL_ISO
                require(not local.is_symlink() and local.stat().st_size==cap,"wrong ISO size")
                with local.open("rb") as f: return f.read(cap+1)
            return {"index.bin":DEMO,"hello.bin":HELLO}[leaf]
        for i,url in enumerate(self.urls):
            try: return https(url,leaf,cap)
            except (ssl.SSLError,ValueError): raise
            except (OSError,http.client.HTTPException):
                if i+1==len(self.urls): raise
                print("Origin unavailable, trying configured HTTPS mirror")
    def get(self,name):
        _,size,digest=self.rows[name]
        data=self.read(name+".bin",size)
        require(len(data)==size and sha(data)==digest,"payload mismatch")
        return data
    def serve(self,q):
        if q==b"INDEX": return self.index
        if q==b"PING": return b"PONG"
        if q==b"TLS": return https(self.origin or "https://example.com","",0,True)
        require(q.startswith(b"GET "),"unknown request")
        name=q[4:].decode("ascii")
        require(name in self.rows and name!="system","not a data package")
        return self.get(name)

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(8)
        try:
            line=self.rfile.readline(32)
            require(line.endswith(b"\n"),"bad request")
            data=self.server.repo.serve(line[:-1])
        except (ValueError,OSError,KeyError,http.client.HTTPException) as e:
            print("Denied:",e,flush=True)
            data=b""
        try: self.request.sendall(struct.pack(">I",len(data))+data)
        except OSError: pass

class Server(socketserver.TCPServer):
    def __init__(self,repo,port=PORT):
        self.repo=repo
        super().__init__(("127.0.0.1",port),Handler)

def stage(repo,serial,digest):
    require(serial==repo.serial and "system" in repo.rows,"wrong release or missing ISO")
    require(digest.lower()==repo.rows["system"][2].hex(),"wrong ISO digest")
    data=repo.get("system")
    require(data[32769:32774]==b"CD001","not ISO9660")
    path=Path("NullOS-"+str(serial)+".iso")
    with path.open("xb") as f:
        try:
            f.write(data)
            f.flush()
        except BaseException:
            f.close()
            path.unlink()
            raise
    print("Verified and staged:",path.resolve(),sha(data).hex())

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=p.add_subparsers(dest="command")
    pub=sub.add_parser("publish")
    pub.add_argument("serial",type=int)
    pub.add_argument("input",type=Path)
    pub.add_argument("output",type=Path)
    pub.add_argument("--iso",type=Path)
    for cmd in ("serve","stage"):
        z=sub.add_parser(cmd)
        if cmd=="stage":
            z.add_argument("serial",type=int)
            z.add_argument("digest")
        group=z.add_mutually_exclusive_group()
        group.add_argument("--local",type=Path)
        group.add_argument("--origin")
        z.add_argument("--mirror")
    a=p.parse_args()
    if not a.command: a=p.parse_args(["serve"])
    if a.command=="publish": return publish(a)
    repo=Repo(a)
    if a.command=="stage": return stage(repo,a.serial,a.digest)
    print("Catalog",repo.serial,"verified. Restart helper to refresh. Ctrl+C to stop.")
    with Server(repo) as server:
        print("NullOS: 127.0.0.1:"+str(PORT),flush=True)
        server.serve_forever()
if __name__=="__main__":
    try: main()
    except KeyboardInterrupt: pass
    except (OSError,ValueError,KeyError,http.client.HTTPException) as e:
        raise SystemExit("Repo: "+str(e))
'''

TESTREPO=r'''/* AST and real NullFS using temporary ATA sectors and a fake transport. */
#define NULLOS_77_TEST 1
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "kernel/shell/commands.c"
#include "kernel/drivers/ata.h"
#include "kernel/fs/rootfs.h"
static FILE *disk;
uint32_t ata_sector_count(void){return 96*2048;}
bool ata_read_sector(uint32_t lba,void *out){
    assert(lba>=ATA_FS_START && lba<ata_sector_count());
    return !fseek(disk,lba*512L,SEEK_SET) && fread(out,512,1,disk)==1;
}
bool ata_write_sector(uint32_t lba,const void *in){
    assert(lba>=ATA_FS_START && lba<ata_sector_count());
    return !fseek(disk,lba*512L,SEEK_SET) && fwrite(in,512,1,disk)==1;
}
bool rtc_read(struct rtc_time *t){(void)t;return false;}
static char log713[2048];
static unsigned pos;
void vga_putc(struct vga_console *c,char x){
    (void)c;assert(pos<2047);log713[pos++]=x;log713[pos]=0;
}
void vga_write(struct vga_console *c,const char *text){while(*text)vga_putc(c,*text++);}
static unsigned busy,count713,broken;
static uint8_t cat[CAT_MAX],item[ITEM_MAX];
static unsigned catsz,itemsz;
unsigned socket_count(void){return busy;}
void socket_pump(void){}
void socket_close(unsigned slot){assert(!slot);busy=0;}
bool socket_done(unsigned slot,unsigned *n,const char **err){
    assert(!slot);*n=count713;*err=0;return true;
}
const char *socket_start(unsigned slot,IP ip,uint16_t port,const uint8_t *q,
                         unsigned n,uint8_t *out,unsigned cap){
    assert(!busy && !slot && ip==HOST713 && port==PORT713);
    busy=1;
    bool index=n==6 && !memcmp(q,"INDEX\n",6);
    assert(index || (n==10 && !memcmp(q,"GET hello\n",10)));
    unsigned size=index?catsz:itemsz;
    assert(size+4<=cap);
    count713=size+4;
    out[0]=out[1]=0;out[2]=size>>8;out[3]=size;
    memcpy(out+4,index?cat:item,size);
    if(broken==1) out[count713-1]^=1;
    if(broken==2) count713--;
    return 0;
}
static void check713(unsigned uid,char *cmd,const char *args,const char *message){
    char buf[80];strcpy(buf,args);
    pos=0;log713[0]=0;
    assert(repo713(NULL,uid,cmd,buf));
    if(!strstr(log713,message)){puts(log713);fprintf(stderr,"Expected: %s\n",message);assert(0);}
    assert(!busy);
}
static unsigned load713(const char *path,uint8_t *out,unsigned cap){
    FILE *file=fopen(path,"rb");assert(file);
    unsigned len=fread(out,1,cap,file);fclose(file);return len;
}
int main(int argc,char **argv){
    assert(argc==4 || argc==5);
    disk=fopen(argv[1],"r+b");assert(disk);
    catsz=load713(argv[2],cat,CAT_MAX);itemsz=load713(argv[3],item,ITEM_MAX);
    assert(catalog_ok(cat,catsz));
    assert(!catalog_ok(cat,catsz-1));
    cat[5]^=1;assert(!catalog_ok(cat,catsz));cat[5]^=1;
    assert(nullfs_mount() && nullfs_directory_init() && rootfs_init());
    check713(1001,"update","","Root required");
    check713(0,"pkg","search","Run ast update");
    broken=1;check713(0,"update","","Invalid catalog");
    broken=0;check713(0,"update","","verified");
    check713(0,"pkg","search","hello");
    check713(0,"pkg","install ../hello","No matching");
    broken=2;check713(0,"get","hello","incomplete");
    broken=1;check713(0,"pkg","install hello","checksum mismatch");
    struct nullfs_entry e;
    assert(!nullfs_lookup("/usr/share/ast-hello",&e));
    broken=0;check713(0,"get","hello","100%");
    check713(0,"pkg","install hello","installed");
    assert(nullfs_lookup("/var/lib/packages/ast-hello",&e));
    assert(nullfs_mount() && nullfs_directory_init());
    check713(0,"pkg","search hello","hello");
    uint32_t n;
    assert(nullfs_read_file("/usr/share/ast-hello",bytes713,ITEM_MAX,&n) && n==itemsz && !memcmp(bytes713,item,n));
    if(argc==5){
        check713(0,"upgrade","","stage ");
        catsz=load713(argv[4],cat,CAT_MAX);
        check713(0,"update","","Rollback");
    }
    fclose(disk);
    puts("PASS: RSA/SHA256, AST permissions, bad signature, truncation, tamper, install, real NullFS remount");
    return 0;
}
'''

if __name__=="__main__":
    try: main(sys.argv[1:])
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired,OSError) as e:
        stop("Update stopped: "+str(e))

#!/usr/bin/env python3
"""NullOS 7.7 installer for the Chapter 7.5+ driver + AST shell.

Run at the repository root: python3 tools/nullos-77.py
--test recreates a private, offline simulated Ethernet peer. No host networking.
--check performs the installation and tests in a private staging directory only.
--undo build-backup-77-... restores sources only if unchanged since this patch.
No dependencies beyond Python 3 and the development gcc/binutils toolchain.
"""
from pathlib import Path
import os, sys, re, hashlib, tempfile, subprocess, json, shutil

D=Path('kernel/drivers')
S=Path('kernel/shell')
DH=D/'dhcp.c'
NI=S/'net.inc'
AST=S/'ast.inc'
EXTRA=[D/'inet77.h',D/'inet77.inc',S/'net77.inc']
ALL=[DH,NI,AST]+EXTRA
def stop(s): raise SystemExit(s)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def run(cmd,**kw):
    print('+',' '.join(map(str,cmd)),flush=True)
    subprocess.run(cmd,check=True,timeout=40,**kw)

def test(root):
    with tempfile.TemporaryDirectory(prefix='nullos-77-check-') as td:
        t=Path(td)
        common=['gcc','-std=c11','-Wall','-Wextra','-Werror','-m64']
        flags=['-Os','-mno-red-zone','-mgeneral-regs-only','-ffreestanding','-fno-stack-protector','-fno-pie']
        for file in [DH,S/'commands.c']:
            obj=t/(file.stem+'.o')
            run(common+flags+['-c',str(file),'-o',str(obj)],cwd=root)
            for line in subprocess.check_output(['nm',str(obj)],text=True).splitlines():
                if re.search(r'\s[bBC]\s',line):
                    stop("Unexpected BSS in "+str(file)+": "+line)
        (t/'test.c').write_text(TEST)
        run(common+['-O2','-no-pie','-I.',str(t/'test.c'),'-o',str(t/'test')],cwd=root)
        run([str(t/'test')],cwd=root)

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

def undo(b):
    if b.resolve().parent!=Path.cwd() or not b.name.startswith("build-backup-77-"):
        stop("Specify the exact Chapter 7.7 backup folder.")
    info=json.loads((b/"manifest.json").read_text())
    for f in ALL:
        if not f.is_file() or sha(f)!=info[str(f)]: stop("Modified since installation: "+str(f))
    for f in ALL[:3]:
        if not (b/f).is_file(): stop("Backup incomplete.")
    for f in ALL[:3]: shutil.copy2(b/f,f)
    for f in EXTRA: f.unlink()
    print("Restored previous network sources.")

def main(args):
    if not (S/'commands.c').is_file() or not DH.is_file(): stop("Run from your NullOS repository root.")
    if args==['--test']: return test(Path.cwd())
    if len(args)==2 and args[0]=='--undo': return undo(Path(args[1]))
    if args and args!=['--check']: stop("Use --check, --test, --undo BACKUP or no options.")
    original={f:sha(f) for f in ALL[:3]}
    out=patch()
    with tempfile.TemporaryDirectory(prefix='nullos-77-stage-') as td:
        stage=Path(td)
        shutil.copytree("kernel",stage/"kernel",symlinks=True)
        for f,s in out.items():
            if stage not in (stage/f).resolve().parents: stop("Unexpected symlink.")
            (stage/f).write_text(s)
        test(stage)
        if args:
            print("Preflight passed. No source files changed.")
            return
        if any(sha(f)!=old for f,old in original.items()) or any(f.exists() for f in EXTRA):
            stop("Sources changed during tests. Run again.")
        backup=Path(tempfile.mkdtemp(prefix="build-backup-77-",dir="."))
        for f in ALL[:3]:
            (backup/f).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(f,backup/f)
        (backup/'manifest.json').write_text(json.dumps({str(f):sha(stage/f) for f in ALL}))
        try:
            for f in ALL: shutil.copyfile(stage/f,f)
        except BaseException:
            for f in ALL[:3]: shutil.copy2(backup/f,f)
            for f in EXTRA:
                if f.exists(): f.unlink()
            raise
        print("NullOS 7.7 installed. Source backup:",backup.name)
        print("Undo: python3 tools/nullos-77.py --undo",backup.name)

HEADER=r'''#pragma once
#include "ipv4.h"

/* Blocking, shell context with PIT enabled; one transaction at a time.
 * NULL means success. Both functions set *used to received bytes. */
const char *inet_udp_exchange(IP remote, uint16_t port,
    const uint8_t *query, unsigned length, uint8_t *out, unsigned cap, unsigned *used);
const char *inet_tcp_exchange(IP remote, uint16_t port,
    const uint8_t *query, unsigned length, uint8_t *out, unsigned cap, unsigned *used);
const char *inet_resolve(const char *host, IP *address);
const char *inet_http_head(const char *host, IP *remote, const char **summary);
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
static Job job __attribute__((section(".data")))={0};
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
static void input77(IP src,IP dst,unsigned proto,const uint8_t *p,unsigned n)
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
static const char *tcp77(IP dst,uint16_t port,const uint8_t *q,unsigned n,
                         uint8_t *out,unsigned cap,unsigned *used,unsigned mode)
{
    if(used) *used=0;
    if(!q || !n || n>536) return "TCP request must be 1-536 bytes.";
    const char *err=route77(dst,port,out,cap,used);
    if(err) return err;
    job.mode=mode;job.state=J_SYN;job.una=jitter77();job.next=job.una+1;
    unsigned flags=F_SYN,sz=0,attempt=0;
    uint64_t start=timer_ticks(),due=start;
    bool sent=false;
    while(job.state!=J_DONE){
        uint64_t now=timer_ticks();
        if(!eth_link() || job.local!=L.ip){finish77("Link or lease changed.");break;}
        if(job.state==J_DATA && !sent){
            if(n>job.mss){finish77("Request exceeds peer MSS.");break;}
            flags=F_ACK|F_PUSH;sz=n;sent=true;attempt=0;due=now;job.next+=n;
        }
        if(job.state==J_DATA && sent && job.una==job.next && (job.remote_fin || job.complete)){
            job.state=J_FIN;flags=F_FIN|F_ACK;sz=0;attempt=0;due=now;job.next++;
        }
        if(job.state==J_FIN && job.una==job.next &&
           (job.remote_fin || (job.complete && now>=due))){finish77(0);break;}
        if(now-start>=1200 || (job.una!=job.next && now>=due && attempt>=4)){
            finish77(job.complete?0:"TCP timeout.");break;
        }
        if(job.una!=job.next && now>=due){
            unsigned left=sz?(unsigned)(job.next-job.una):0;
            if(!tx77(flags,job.una,q+sz-left,left)){finish77("TCP transmit failed.");break;}
            due=now+(100u<<attempt++);
        }
        wait77();
    }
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
    return 0;
}
'''

if __name__=="__main__":
    try: main(sys.argv[1:])
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired,OSError) as e:
        stop("Network update stopped: "+str(e))

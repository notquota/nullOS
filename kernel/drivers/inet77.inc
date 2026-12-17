/* Included once, after the Chapter 7.5 IPv4 driver. This is not a socket server. */
#include "inet77.h"

enum { J_IDLE, J_UDP, J_SYN, J_DATA, J_FIN, J_DONE };
enum { F_FIN=1, F_SYN=2, F_RST=4, F_PUSH=8, F_ACK=16 };
typedef struct {
    int state;
    IP local, remote;
    uint16_t port, peer, mss;
    uint8_t mac[6], *out;
    unsigned cap, used, mode, head12;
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
#ifndef NULLOS_77_TEST
    unsigned before=job.used,ack=job.una;
#endif
    net_poll();
#ifndef NULLOS_77_TEST
    if(job.state!=J_DONE && !(job.mode==3 && (job.used!=before || job.remote_fin || job.una!=ack))) __asm__ volatile("hlt" ::: "memory");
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
    unsigned room=job.cap-job.used;
    w16(p+14,job.mode==3?(room>16384?16384:room):4096);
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
    if(job.mode==3){
        if(size>job.cap-job.used){(void)tx77(F_ACK,job.next,0,0);return;}
        for(unsigned i=0;i<size;i++) job.out[(job.head12+job.used+i)&65535u]=p[h+i];
        job.used+=size;
    }else if(!job.complete){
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

#include "stream12.inc"
#undef job

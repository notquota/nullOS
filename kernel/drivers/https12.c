#include <string.h>
/* One bounded HTTP/1.1 response over authenticated TLS, never plain HTTP.
 * Download names are individual release artifacts, not URLs. */
#include <bearssl.h>
#include "anchors12.h"
#include "https12.h"
#include "inet77.h"
#include "legacy.h"
#include "../security/crypto.h"
#define DATA12 __attribute__((section(".data")))
static struct {
    br_ssl_client_context sc;
    br_x509_minimal_context xc;
    br_sslio_context io;
    unsigned char tls[BR_SSL_BUFSIZE_BIDI],buf[4096];
    char line[1536];
    unsigned at,end,left,total,cap,metadata;
    uint64_t started;
    bool connected,chunked,done;
} h12 DATA12={0};
static unsigned site12 DATA12=0,rate12 DATA12=0,error12 DATA12=0;
unsigned speed12(void){return rate12;}
unsigned tls_error12(void){return error12;}
const char *origin12(void){return hosts12[site12];}
void https12_close(void){
    if(h12.connected){
        error12=br_ssl_engine_last_error(&h12.sc.eng);
        stream12_close();
    }
    crypto_wipe(&h12,sizeof h12);
}
static int refill(void){
    if(h12.at<h12.end)return 1;
    int n=br_sslio_read(&h12.io,h12.buf,sizeof h12.buf);
    if(n<=0)return 0;
    h12.at=0;h12.end=(unsigned)n;return 1;
}
static int line(void){
    unsigned i=0;
    for(;;){
        if(++h12.metadata>65536 || !refill())return 0;
        unsigned ch=h12.buf[h12.at++];
        if(ch=='\r'){
            h12.line[i]=0;
            return refill() && h12.buf[h12.at++]=='\n';
        }
        if(ch=='\t')ch=' ';
        if(ch<32 || ch>126 || i+1>=sizeof h12.line)return 0;
        h12.line[i++]=(char)(ch>='A' && ch<='Z'?ch+32:ch);
    }
}
static bool same(const char *p,const char *s){
    while(*s && *p==*s){p++;s++;}
    return *p==*s;
}
static bool numeric(const char *s,unsigned radix,unsigned *out){
    unsigned n=0;
    if(!*s)return false;
    while(*s){
        unsigned v=*s>='0'&&*s<='9'?*s-'0':*s>='a'&&*s<='f'?*s-'a'+10:99;
        if(v>=radix || n>(0xffffffffu-v)/radix)return false;
        n=n*radix+v;s++;
    }
    *out=n;return true;
}
static bool headers(void){
    if(!line() || (strncmp(h12.line,"http/1.1 200 ",13) && strncmp(h12.line,"http/1.0 200 ",13)))return false;
    bool framed=false;
    for(;;){
        if(!line())return false;
        if(!*h12.line)return framed;
        char *s=h12.line;
        while(*s && *s!=':'){if(*s==' ')return false;s++;}
        if(!*s || s==h12.line)return false;
        *s++=0;while(*s==' ')s++;
        if(same(h12.line,"content-length")){
            if(framed || !numeric(s,10,&h12.left) || !h12.left || h12.left>h12.cap)return false;
            framed=true;
        }else if(same(h12.line,"transfer-encoding")){
            if(framed || !same(s,"chunked"))return false;
            framed=h12.chunked=true;
        }else if(same(h12.line,"content-encoding") && !same(s,"identity"))return false;
    }
}
static bool next_chunk(void){
    if(!h12.chunked){h12.done=true;return true;}
    if(h12.total && (!line() || *h12.line))return false;
    if(!line() || !numeric(h12.line,16,&h12.left) || h12.left>h12.cap-h12.total)return false;
    if(!h12.left){
        if(!line() || *h12.line)return false;
        h12.done=true;
    }
    return true;
}
static const char *body(uint8_t *p,unsigned n,bool exact){
    while(n && !h12.done){
        if(!h12.left){
            if(!next_chunk())return "Bad HTTPS chunks.";
            if(h12.done)break;
        }
        if(!refill())return "Short HTTPS response.";
        unsigned part=h12.end-h12.at;
        if(part>n)part=n;
        if(part>h12.left)part=h12.left;
        memcpy(p,h12.buf+h12.at,part);
        p+=part;h12.at+=part;h12.total+=part;h12.left-=part;n-=part;
    }
    if(h12.total==h12.cap && !h12.done && (!next_chunk() || !h12.done))return "Excess HTTPS data.";
    if((exact && n) || !h12.total)return "Incorrect HTTPS length.";
    uint64_t ticks=timer_ticks()-h12.started;
    rate12=(unsigned)(100ull*h12.total/(ticks?ticks:1));
    return 0;
}
static char *add(char *p,const char *s){while(*s)*p++=*s++;return p;}
/* Optional host OS entropy for VMs without a hardware RNG. Kept separate
 * from the connection object, which is wiped between HTTPS requests. */
static br_hmac_drbg_context host_rng DATA12={0};
static bool host_ready DATA12=false;
int https_seed22(const char *hex)
{
    uint8_t raw[32]={0};
    int ok=0;
    if(!hex || strlen(hex)!=64) return 0;
    unsigned varied=0;
    for(unsigned i=0;i<64;i++){
        unsigned ch=(unsigned char)hex[i];
        if(ch>='A' && ch<='F') ch+='a'-'A';
        if(ch>='0' && ch<='9') ch-='0';
        else if(ch>='a' && ch<='f') ch=ch-'a'+10;
        else goto done;
        raw[i/2]=(raw[i/2]<<4)|ch;
    }
    for(unsigned i=1;i<32;i++) varied|=raw[i]^raw[0];
    if(!varied) goto done;
    if(host_ready) br_hmac_drbg_update(&host_rng,raw,sizeof raw);
    else br_hmac_drbg_init(&host_rng,&br_sha256_vtable,raw,sizeof raw);
    host_ready=true;
    ok=1;
done:
    crypto_wipe(raw,sizeof raw);
    return ok;
}
static const char *begin12(const char *leaf,unsigned cap){
    https12_close();error12=0;
    uint32_t days,sec;
    unsigned char seed[32];
    if(!cap || !*leaf || strlen(leaf)>64 || *leaf=='.')return "Bad artifact name.";
    for(const char *p=leaf;*p;p++)
        if(!((*p>='a' && *p<='z')||(*p>='A'&&*p<='Z')||(*p>='0'&&*p<='9')||*p=='.'||*p=='-'||*p=='_'))return "Bad release path.";
    if(!rtc_tls12(&days,&sec))return "Invalid RTC date. Set VM clock to UTC.";
    if(!crypto_random_salt(seed) || !crypto_random_salt(seed+16)){
        crypto_wipe(seed,sizeof seed);
        if(!host_ready) return "No RDRAND. Run ast net seed as root before HTTPS.";
        br_hmac_drbg_generate(&host_rng,seed,sizeof seed);
    }
    static const uint16_t suites[]={
        BR_TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305_SHA256,
        BR_TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305_SHA256,
        BR_TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256,
        BR_TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256};
    br_ssl_client_init_full(&h12.sc,&h12.xc,roots12,sizeof roots12/sizeof roots12[0]);
    br_ssl_engine_context *eng=&h12.sc.eng;
    br_ssl_engine_set_versions(eng,BR_TLS12,BR_TLS12);
    br_ssl_engine_set_suites(eng,suites,sizeof suites/sizeof suites[0]);
    br_x509_minimal_set_minrsa(&h12.xc,256);
    br_x509_minimal_set_time(&h12.xc,days,sec);
    br_ssl_engine_set_buffer(eng,h12.tls,sizeof h12.tls,1);
    br_ssl_engine_inject_entropy(eng,seed,sizeof seed);
    crypto_wipe(seed,sizeof seed);
    if(!br_ssl_client_reset(&h12.sc,origin12(),0))return "TLS setup failed.";
    IP ip;
    const char *why=inet_resolve(origin12(),&ip);
    if(why)return why;
    why=stream12_open(ip);
    if(why)return why;
    h12.connected=true;h12.cap=cap;
    br_sslio_init(&h12.io,eng,stream12_recv,0,stream12_send,0);
    char q[640],*p=add(q,"GET ");
    p=add(p,dirs12[site12]);p=add(p,leaf);
    p=add(p," HTTP/1.1\r\nHost: ");p=add(p,origin12());
    p=add(p,"\r\nAccept-Encoding: identity\r\nUser-Agent: NullOS/12\r\nConnection: close\r\n\r\n");
    h12.started=timer_ticks();
    if(br_sslio_write_all(&h12.io,q,(size_t)(p-q)) || br_sslio_flush(&h12.io))
        return "TLS connection failed. Check CA, RTC and network.";
    if(!headers())return "HTTPS: expected 200 with bounded length or chunks.";
    return 0;
}
const char *https12_get(const char *leaf,uint8_t *out,unsigned cap,unsigned *size){
    *size=0;
    bool index=same(leaf,"index") || same(leaf,"index.bin");
    if(index)site12=0;
    const char *e=begin12(leaf,cap);
    if(e && index && sizeof hosts12/sizeof hosts12[0]>1 && !h12.connected){
        site12=1;e=begin12(leaf,cap);
    }
    if(!e)e=body(out,cap,false);
    if(!e)*size=h12.total;
    https12_close();return e;
}
const char *https12_start(const char *leaf,unsigned size){
    const char *e=begin12(leaf,size);
    if(!e && !h12.chunked && h12.left!=size)e="ISO size mismatch.";
    if(e)https12_close();
    return e;
}
const char *https12_part(uint8_t *p,unsigned n){
    if(!h12.connected || n>h12.cap-h12.total)return "Stream not open.";
    const char *e=body(p,n,true);
    if(e || h12.total==h12.cap)https12_close();
    return e;
}

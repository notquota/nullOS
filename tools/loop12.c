/* Host-side TCP adapter for the real guest TLS/HTTP code. Loopback only. */
#include <assert.h>
#include <stdlib.h>
#include <unistd.h>
#include <stdio.h>
#include <time.h>
#include <sys/socket.h>
#include <arpa/inet.h>
#include "kernel/drivers/https12.h"
#include "kernel/drivers/inet77.h"
#include "kernel/drivers/legacy.h"
#include "kernel/security/crypto.h"
static int fd,port,dayoff;
const char *inet_resolve(const char *s,IP *p){(void)s;*p=0x7f000001;return 0;}
const char *stream12_open(IP ip){
    struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons(port),.sin_addr.s_addr=htonl(ip)};
    fd=socket(AF_INET,SOCK_STREAM,0);alarm(8);
    assert(fd>=0 && connect(fd,(void *)&a,sizeof a)==0);
    return 0;
}
void stream12_close(void){alarm(0);close(fd);}
int stream12_recv(void *x,unsigned char *p,size_t n){(void)x;int z=read(fd,p,n>303?303:n);return z>0?z:-1;}
int stream12_send(void *x,const unsigned char *p,size_t n){(void)x;return send(fd,p,n>87?87:n,MSG_NOSIGNAL);}
bool rtc_tls12(uint32_t *days,uint32_t *secs){
    time_t t=time(0);*days=t/86400+719528+dayoff;*secs=t%86400;return true;
}
uint64_t timer_ticks(void){return (uint64_t)time(0)*100;}
static bool no_rng;
bool crypto_random_salt(uint8_t p[16]){return !no_rng && getentropy(p,16)==0;}
#ifndef DIRECT12
void crypto_wipe(void *p,unsigned n){volatile uint8_t *b=p;while(n--)*b++=0;}
int main(int argc,char **argv){
    assert(argc==3);
    port=atoi(argv[1]);dayoff=atoi(argv[2]);if(dayoff==-1)dayoff=0;
    uint8_t data[131075];unsigned n;
    no_rng=true;
    assert(!https_seed22("bad"));
    char hex[65];uint8_t host[32];
    assert(getentropy(host,sizeof host)==0);
    for(int i=0;i<32;i++) sprintf(hex+2*i,"%02x",host[i]);
    assert(https12_get("index.bin",data,32,&n) && !n);
    assert(https_seed22(hex));
    const char *e=https12_get("index.bin",data,32,&n);
    if(atoi(argv[2])){
        assert(e && tls_error12()!=0);printf("PASS: certificate rejected (%u)\n",tls_error12());return 0;
    }
    if(e)fprintf(stderr,"%s %u\n",e,tls_error12());
    assert(!e && n==2 && data[0]=='O' && data[1]=='K');
    for(int j=0;j<2;j++){
        assert(!https12_start(j?"chunk.bin":"system.bin",sizeof data));
        for(unsigned off=0;off<sizeof data;off+=65536)
            assert(!https12_part(data+off,off<131072?65536:3));
        for(unsigned i=0;i<sizeof data;i++)assert(data[i]==(uint8_t)i);
    }
    const char *bad[]={"long","duplicate","short","redirect","both","badchunk","../escape"};
    for(unsigned i=0;i<sizeof bad/sizeof bad[0];i++)assert(https12_get(bad[i],data,32,&n) && !n);
    puts("PASS: TLS 1.2, fragmented HTTP, fixed/chunked ISO streaming, malformed responses rejected");
}
#else
void set_port12(int n){port=n;}
#endif

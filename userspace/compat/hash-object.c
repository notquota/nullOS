/* Read-only Git SHA-1 blob ID. No filters, index or object database.
 * This digest is for format interoperability, not package authentication. */
#include "linux.h"
struct sha { uint32_t h[5]; uint64_t count; uint8_t block[64]; };
static uint32_t rol(uint32_t x,unsigned n){return (x<<n)|(x>>(32-n));}
static void compress(struct sha *s)
{
    uint32_t w[80];
    for(unsigned i=0;i<16;i++){
        uint8_t *p=s->block+4*i;
        w[i]=(uint32_t)p[0]<<24 | (uint32_t)p[1]<<16 | (uint32_t)p[2]<<8 | p[3];
    }
    for(unsigned i=16;i<80;i++) w[i]=rol(w[i-3]^w[i-8]^w[i-14]^w[i-16],1);
    uint32_t a=s->h[0],b=s->h[1],c=s->h[2],d=s->h[3],e=s->h[4];
    for(unsigned i=0;i<80;i++){
        uint32_t f,k;
        if(i<20){f=(b&c)|(~b&d);k=0x5a827999;}
        else if(i<40){f=b^c^d;k=0x6ed9eba1;}
        else if(i<60){f=(b&c)|(c&d)|(b&d);k=0x8f1bbcdc;}
        else {f=b^c^d;k=0xca62c1d6;}
        uint32_t tmp=rol(a,5)+f+e+k+w[i];
        e=d;d=c;c=rol(b,30);b=a;a=tmp;
    }
    s->h[0]+=a;s->h[1]+=b;s->h[2]+=c;s->h[3]+=d;s->h[4]+=e;
}
static void push(struct sha *s,uint8_t x)
{
    s->block[s->count++%64]=x;
    if(!(s->count%64)) compress(s);
}
int main(int argc,char **argv)
{
    if(argc!=2){say("hash-object: grant one file with --file PATH\n");return 2;}
    long fd=call3(257,-100,(long)argv[1],0);
    if(fd<0){say("hash-object: cannot open input\n");return 3;}
    long len=call3(8,fd,0,2);
    if(len<0 || call3(8,fd,0,0)!=0) return 4;
    struct sha s={.h={0x67452301,0xefcdab89,0x98badcfe,0x10325476,0xc3d2e1f0}};
    for(const char *p="blob ";*p;p++) push(&s,*p);
    char tmp[24];
    char *digits=decimal(tmp+24,len);
    do{push(&s,*digits);}while(*digits++);
    while(len){
        uint8_t buf[512];
        long n=call3(0,fd,(long)buf,len>512?512:len);
        if(n<=0) return 5;
        for(long i=0;i<n;i++) push(&s,buf[i]);
        len-=n;
    }
    if(call3(3,fd,0,0)<0) return 6;
    uint64_t bits=s.count*8;
    push(&s,128);
    while(s.count%64!=56) push(&s,0);
    for(int i=56;i>=0;i-=8) push(&s,bits>>i);
    char out[42];
    for(unsigned i=0;i<40;i++)
        out[i]="0123456789abcdef"[(s.h[i/8]>>(28-4*(i%8)))&15];
    out[40]='\n';out[41]=0;
    return say(out);
}

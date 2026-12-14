#pragma once
#include "release.h"
#include "crypto.h"

/* Shared, byte-oriented disk format. Never rely on compiler struct packing. */
enum { BASE11=32768, SPAN11=49152, HEADER11=1536, LIMIT11=SPAN11*512-HEADER11,
       ISO_KERNEL11=33*2048, MAGIC11=0x41423110 };
static inline unsigned little11(const uint8_t *p)
{
    return p[0]|(unsigned)p[1]<<8|(unsigned)p[2]<<16|(unsigned)p[3]<<24;
}
static inline const uint8_t *system11(const uint8_t *cat,unsigned n)
{
    if(!catalog_ok(cat,n)) return 0;
    for(unsigned j=8;j<n-256;j+=64){
        const uint8_t *r=cat+j;
        if(!crypto_equal(r,(const uint8_t *)"system",7)) continue;
        unsigned len=be713(r+28);
        if(be713(r+24)!=be713(cat+4) || len<=ISO_KERNEL11 || len>LIMIT11 || len%2048)
            return 0;
        return r;
    }
    return 0;
}
static inline const uint8_t *row11(const uint8_t *h)
{
    if(!crypto_equal(h,(const uint8_t *)"NULAB011",8)) return 0;
    return system11(h+16,little11(h+8));
}
/* The signed ISO must use NullOS's exact layout and the A/B handoff ABI. */
static inline unsigned kernel11(const uint8_t *row,const uint8_t *iso)
{
    if(!row) return 0;
    unsigned size=be713(row+28);
    const uint8_t *h=iso+32*2048,*k=iso+ISO_KERNEL11;
    if(!payload_ok(row,iso,size) ||
       !crypto_equal(iso+32769,(const uint8_t *)"CD001",5) ||
       little11(h)!=0x314b534e || little11(h+12)) return 0;
    unsigned n=little11(h+4),sum=0;
    if(n<11 || n>size-ISO_KERNEL11 || size-ISO_KERNEL11-n>=2048 ||
       k[0]!=0xeb || k[1]!=8 || !crypto_equal(k+2,(const uint8_t *)"NULK0011",8)) return 0;
    for(unsigned j=0;j<n;j++) sum+=k[j];
    return sum==little11(h+8)?n:0;
}
static inline int choose11(const uint8_t *a,const uint8_t *b,unsigned key,unsigned *length)
{
    const uint8_t *ra=row11(a),*rb=row11(b);
    unsigned x=kernel11(ra,a+HEADER11),y=kernel11(rb,b+HEADER11);
    if(!x && !y) return -1;
    if(y && (!x || key=='B' || (key!='A' && be713(rb+24)>be713(ra+24)))){
        *length=y;return 1;
    }
    *length=x;return 0;
}

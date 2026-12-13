#pragma once
#include "firmware.h"
#include <stdbool.h>

typedef bool (*BmiWrite)(const uint8_t *,unsigned,void *);

static inline bool bmi_stream(AthBlob b,BmiWrite write,void *ctx)
{
    if(!b.p || !b.n || !write) return false;
    /* x86-64 little endian. Stream start, data, flush. */
    uint32_t msg[64]={13,0x1234};
    uint8_t *p=(uint8_t *)msg;
    if(!write(p,8,ctx)) return false;
    while(b.n){
        size_t n=b.n>248?248:b.n;
        if(n>=4) n&=~(size_t)3;
        unsigned len=n<4?4:(unsigned)n;
        msg[0]=14;msg[1]=len;
        for(unsigned i=0;i<len;i++) p[i+8]=i<n?b.p[i]:0;
        if(!write(p,len+8,ctx)) return false;
        b.p+=n;b.n-=n;
    }
    msg[0]=13;msg[1]=0;
    return write(p,8,ctx);
}

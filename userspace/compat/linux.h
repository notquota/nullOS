#ifndef LX813_H
#define LX813_H
#include <stdint.h>
#ifdef COMPAT_MODEL
long call3(long,long,long,long);
#else
static inline long call3(long nr,long a,long b,long c)
{
    __asm__ volatile("syscall" : "+a"(nr) : "D"(a),"S"(b),"d"(c) : "rcx","r11","cc","memory");
    return nr;
}
#endif
static inline int say(const char *s)
{
    long n=0;
    while(s[n]) n++;
    while(n){
        long r=call3(1,1,(long)s,n);
        if(r<=0) return 1;
        s+=r;n-=r;
    }
    return 0;
}
static inline char *decimal(char *end,unsigned long value)
{
    *--end=0;
    do{*--end='0'+value%10;value/=10;}while(value);
    return end;
}
#endif

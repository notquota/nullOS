/* Freestanding byte routines needed by the TLS library. */
#include <stddef.h>
#include <stdint.h>
void *memcpy(void *d,const void *s,size_t n){
    uint8_t *a=d;const uint8_t *b=s;
    while(n--)*a++=*b++;
    return d;
}
void *memmove(void *d,const void *s,size_t n){
    uint8_t *a=d;const uint8_t *b=s;
    if((uintptr_t)d<=(uintptr_t)s)return memcpy(d,s,n);
    while(n){--n;a[n]=b[n];}
    return d;
}
void *memset(void *d,int v,size_t n){
    uint8_t *a=d;
    while(n--)*a++=(uint8_t)v;
    return d;
}
int memcmp(const void *a,const void *b,size_t n){
    const uint8_t *x=a,*y=b;
    for(size_t i=0;i<n;i++)if(x[i]!=y[i])return x[i]-y[i];
    return 0;
}
size_t strlen(const char *s){size_t n=0;while(s[n])n++;return n;}
int strncmp(const char *a,const char *b,size_t n){
    for(size_t i=0;i<n;i++){
        int d=(unsigned char)a[i]-(unsigned char)b[i];
        if(d || !a[i])return d;
    }
    return 0;
}

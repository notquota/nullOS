#include "c9.h"
/* Small freestanding subset. Syscalls return negative errno directly. */
size_t strlen(const char *p){size_t n=0;while(p[n]) n++;return n;}
void *memcpy(void *out,const void *in,size_t n){
    unsigned char *p=out;const unsigned char *q=in;
    while(n--) *p++=*q++;
    return out;
}
void *memset(void *out,int byte,size_t n){
    unsigned char *p=out;while(n--) *p++=byte;return out;
}
int memcmp(const void *x,const void *y,size_t n){
    const unsigned char *a=x,*b=y;
    for(size_t i=0;i<n;i++) if(a[i]!=b[i]) return a[i]-b[i];
    return 0;
}
int strcmp(const char *a,const char *b){
    while(*a && *a==*b){a++;b++;}return (unsigned char)*a-(unsigned char)*b;
}
/* 32 KiB first-fit allocator. 16-byte unit map is private to the ELF. */
static _Alignas(16) uint8_t arena[32768];
static uint16_t spans[2048];
void *malloc(size_t n){
    if(!n || n>sizeof arena) return NULL;
    unsigned units=(n+15)/16,run=0;
    for(unsigned i=0;i<2048;i++){
        if(spans[i]) run=0;
        else if(++run==units){
            unsigned start=i+1-units;
            spans[start]=units;
            for(unsigned j=start+1;j<=i;j++) spans[j]=65535;
            return arena+16*start;
        }
    }
    return NULL;
}
void free(void *ptr){
    uintptr_t off=(uintptr_t)ptr-(uintptr_t)arena;
    if(off>=sizeof arena || off%16) return;
    unsigned start=off/16,n=spans[start];
    if(n>2048-start) return;
    while(n--) spans[start+n]=0;
}
void *calloc(size_t n,size_t bytes){
    if(!n || bytes>SIZE_MAX/n) return NULL;
    void *p=malloc(n*bytes);return p?memset(p,0,n*bytes):NULL;
}
ssize_t write(int fd,const void *s,size_t n){return call3(1,fd,(long)s,n);}
ssize_t read(int fd,void *s,size_t n){return call3(0,fd,(long)s,n);}
long lseek(int fd,long off,int from){return call3(8,fd,off,from);}
int close(int fd){return call3(3,fd,0,0);}
int open(const char *s,int flags){
    register long mode __asm__("r10")=0600;
    long nr=257;
    __asm__ volatile("syscall":"+a"(nr):"D"(-100L),"S"(s),"d"((long)flags),"r"(mode):"rcx","r11","cc","memory");
    return nr;
}
int pipe(int *f){return call3(22,(long)f,0,0);}
int fork(void){return call3(57,0,0,0);}
int waitpid(int id,int *status,int opt){
    register long ru __asm__("r10")=0;
    long nr=61;
    __asm__ volatile("syscall":"+a"(nr):"D"((long)id),"S"(status),"d"((long)opt),"r"(ru):"rcx","r11","cc","memory");
    return nr;
}
int dup(int fd){return call3(32,fd,0,0);}
int write_all(int fd,const void *ptr,size_t n){
    const uint8_t *p=ptr;
    while(n){long r=write(fd,p,n);if(r<=0) return -1;p+=r;n-=r;}
    return 0;
}
int puts(const char *p){return write_all(1,p,strlen(p)) || write_all(1,"\n",1)?-1:0;}

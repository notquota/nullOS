#include "null.h"
#include <stdarg.h>
/* NullOS userspace ABI. Syscall 5 returns the task's own read-only view.
 * No file was granted if it returns zero. No kernel pointer is exposed. */
struct view89 { uint64_t size; char path[256]; unsigned char bytes[]; };
#ifdef N89_MODEL
extern long call89(long,long,long);
#else
static long call89(long op,long a,long b)
{
    __asm__ volatile("int $0x80":"+a"(op):"D"(a),"S"(b):"memory","cc");
    return op;
}
#endif
static int last_error;
int *null_errno(void){return &last_error;}
static long error89(int code){last_error=code;return -1;}
size_t strlen(const char *s){size_t n=0;while(s[n]) n++;return n;}
int strcmp(const char *a,const char *b){
    while(*a && *a==*b){a++;b++;}
    return (unsigned char)*a-(unsigned char)*b;
}
void *memset(void *dst,int ch,size_t n){
    unsigned char *d=dst;while(n--) *d++=(unsigned char)ch;return dst;
}
void *memcpy(void *dst,const void *src,size_t n){
    const unsigned char *s=src;unsigned char *d=dst;
    while(n--) *d++=*s++;
    return dst;
}
void *memmove(void *dst,const void *src,size_t n){
    if((uintptr_t)dst<(uintptr_t)src) return memcpy(dst,src,n);
    unsigned char *d=dst;const unsigned char *s=src;
    while(n){--n;d[n]=s[n];}
    return dst;
}
int memcmp(const void *a,const void *b,size_t n){
    const unsigned char *x=a,*y=b;
    for(size_t i=0;i<n;i++) if(x[i]!=y[i]) return x[i]-y[i];
    return 0;
}
/* 64 KiB per-process heap with 16-byte aligned blocks, first fit and coalescing. */
typedef union {struct {size_t bytes,used;};unsigned char storage[16];} Cell;
static _Alignas(16) Cell arena[4096];
static Cell *next89(Cell *p){return p+1+p->bytes/16;}
static void merge89(Cell *p){
    Cell *q=next89(p);
    while(q<arena+4096 && !q->used){p->bytes+=16+q->bytes;q=next89(p);}
}
void *malloc(size_t n){
    if(!n || n>sizeof(arena)-16){errno=ENOMEM;return 0;}
    n=(n+15)&~(size_t)15;
    if(!arena->bytes) arena->bytes=sizeof(arena)-16;
    for(Cell *p=arena;p<arena+4096;p=next89(p)){
        if(p->used) continue;
        merge89(p);
        if(p->bytes<n) continue;
        if(p->bytes>=n+32){
            size_t spare=p->bytes-n-16;p->bytes=n;
            Cell *q=next89(p);q->bytes=spare;q->used=0;
        }
        p->used=1;return p+1;
    }
    errno=ENOMEM;return 0;
}
void free(void *ptr){if(ptr){Cell *p=(Cell *)ptr-1;p->used=0;merge89(p);}}
void *calloc(size_t n,size_t size){
    if(size && n>SIZE_MAX/size){errno=ENOMEM;return 0;}
    void *p=malloc(n*size);return p?memset(p,0,n*size):0;
}
void *realloc(void *ptr,size_t n){
    if(!ptr) return malloc(n);
    if(!n){free(ptr);return 0;}
    Cell *p=(Cell *)ptr-1;
    if(p->bytes>=n) return ptr;
    void *q=malloc(n);
    if(q){memcpy(q,ptr,p->bytes);free(ptr);}
    return q;
}

static struct { const struct view89 *v; size_t pos; } fd89[4];
static int index89(int fd){return fd>=3 && fd<7 && fd89[fd-3].v?fd-3:-1;}
int open(const char *name,int flags){
    if(flags!=O_RDONLY) return (int)error89(EROFS);
    const struct view89 *v=(const void *)(uintptr_t)call89(5,0,0);
    if(!name || !v || strcmp(name,v->path)) return (int)error89(ENOENT);
    for(int i=0;i<4;i++) if(!fd89[i].v){fd89[i].v=v;fd89[i].pos=0;return i+3;}
    return (int)error89(EMFILE);
}
int close(int fd){
    int i=index89(fd);
    if(i<0) return (int)error89(EBADF);
    fd89[i].v=0;return 0;
}
off_t lseek(int fd,off_t off,int whence){
    int i=index89(fd);if(i<0) return error89(EBADF);
    long size=(long)fd89[i].v->size;
    long base=whence==SEEK_SET?0:whence==SEEK_CUR?(long)fd89[i].pos:whence==SEEK_END?size:-1;
    if(base<0 || off< -base || off>INT64_MAX-base) return error89(EINVAL);
    fd89[i].pos=(size_t)(base+off);
    return base+off;
}
ssize_t read(int fd,void *buf,size_t n){
    int i=index89(fd);if(i<0) return error89(EBADF);
    const struct view89 *v=fd89[i].v;
    if(fd89[i].pos>=v->size || !n) return 0;
    size_t rem=v->size-fd89[i].pos;
    if(n>rem) n=rem;
    memcpy(buf,v->bytes+fd89[i].pos,n);fd89[i].pos+=n;
    return (long)n;
}
ssize_t write(int fd,const void *src,size_t n){
    if(fd!=1 && fd!=2) return error89(EBADF);
    size_t sent=0;
    while(sent<n){
        size_t k=n-sent;if(k>256) k=256;
        long rc=call89(1,(long)((const char *)src+sent),(long)k);
        if(rc<=0) return sent?(long)sent:error89(rc<0?(int)-rc:5);
        sent+=(size_t)rc;
    }
    return (long)sent;
}
int isatty(int fd){return fd==1 || fd==2;}
pid_t getpid(void){return (pid_t)call89(2,0,0);}
int sched_yield(void){return (int)call89(3,0,0);}
_Noreturn void _exit(int code){call89(4,code,0);for(;;){}}
int putchar(int ch){
    unsigned char b=(unsigned char)ch;return write(1,&b,1)==1?b:-1;
}
int puts(const char *s){
    size_t n=strlen(s);
    return write(1,s,n)==(long)n && putchar('\n')>=0?0:-1;
}
int printf(const char *fmt,...){
    va_list ap;va_start(ap,fmt);int total=0;
    while(*fmt){
        char scratch[16],*p=scratch+sizeof scratch;
        const char *data=0;size_t n=0;
        if(*fmt!='%'){
            data=fmt;while(*fmt && *fmt!='%') fmt++;n=(size_t)(fmt-data);
        }else{
            char c=*++fmt;
            if(!c){total=-1;break;}
            fmt++;
            if(c=='s'){
                data=va_arg(ap,const char *);if(!data)data="(null)";n=strlen(data);
            }else if(c=='c' || c=='%'){
                scratch[0]=c=='%'?'%':(char)va_arg(ap,int);data=scratch;n=1;
            }else if(c=='x' || c=='d' || c=='u'){
                unsigned base=c=='x'?16:10,value;int neg=0;
                if(c=='d'){
                    int v=va_arg(ap,int);neg=v<0;value=neg?0u-(unsigned)v:(unsigned)v;
                }else value=va_arg(ap,unsigned);
                do{*--p="0123456789abcdef"[value%base];value/=base;}while(value);
                if(neg)*--p='-';
                data=p;n=(size_t)(scratch+sizeof scratch-p);
            }else{total=-1;break;}
        }
        if(n>(size_t)(INT32_MAX-total) || write(1,data,n)!=(long)n){total=-1;break;}
        total+=(int)n;
    }
    va_end(ap);return total;
}

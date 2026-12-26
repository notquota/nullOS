#include <elf.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "kernel/process/native.h"
#include "kernel/arch/x86_64/user_mode.h"
struct mapped {uint64_t base,n;unsigned flags;uint8_t *p;};
static struct mapped maps[80];
static unsigned nm,active;
static void *mk(void){assert(nm==0);return maps;}
static void drop(void *space){
    assert(space==maps && !active);
    while(nm) free(maps[--nm].p);
}
static bool map(void *space,uint64_t va,uint64_t n,unsigned flags){
    assert(space==maps && n && !(va%4096) && !(n%4096) && nm<80);
    assert((flags&USER_R) && !((flags&USER_W) && (flags&USER_X)));
    for(unsigned i=0;i<nm;i++) assert(va+n<=maps[i].base || maps[i].base+maps[i].n<=va);
    maps[nm++]=(struct mapped){va,n,flags,calloc(1,n)};return true;
}
static struct mapped *lookup(uint64_t va,size_t n){
    for(unsigned i=0;i<nm;i++) if(va>=maps[i].base && va-maps[i].base<maps[i].n &&
           n<=maps[i].n-(va-maps[i].base)) return &maps[i];
    return NULL;
}
static void *ptr(uint64_t va,size_t n){
    struct mapped *m=lookup(va,n);assert(m);return m->p+(va-m->base);
}
static bool load(void *space,uint64_t va,const void *p,size_t n){
    assert(space==maps);memcpy(ptr(va,n),p,n);return true;
}
static bool rd(void *space,uint64_t va,void *p,size_t n){
    assert(space==maps);if(!lookup(va,n))return false;
    memcpy(p,ptr(va,n),n);return true;
}
static void activate(void *s){active=s!=NULL;}
static char output[8193];static size_t used;
static void pc(char ch){assert(used<8192);output[used++]=ch;output[used]=0;}
static void tick(void){}
_Noreturn void kernel_panic(const char *msg){fprintf(stderr,"%s\n",msg);abort();}
bool user_mode_ready(void){return true;}
bool user_mode_build_frame(uintptr_t ip,uintptr_t sp,struct user_mode_frame *f){
    assert((sp&15)==0 && (lookup(ip,1)->flags&USER_X));
    *f=(struct user_mode_frame){ip,0x1b,0x202,sp,0x23};return true;
}
/* Mock CPU and memory only: use the real loader, task scheduler, fault
 * handler and compiled application source with a register marshalling shim. */
#define COMPAT_MODEL
#define main probe
#include "lprobe.c"
#undef main
#define main gitblob
#include "hash-object.c"
#undef main
#define main preview
#include "nview.c"
#undef main

static bool copyout(void *s,uint64_t addr,const void *src,size_t n){
    struct mapped *m=lookup(addr,n);
    return active && m && (m->flags&USER_W) && load(s,addr,src,n);
}
static struct user_frame f;
static uint64_t opcode;
static int app;
static long dispatch(long nr,long a,long b,long c){
    f.rax=nr;f.rdi=a;f.rsi=b;f.rdx=c;f.rip=opcode;
    assert(user_task_fault(&f,6) && f.rip==opcode+2 && f.rcx==f.rip && f.r11==f.rflags);
    return (long)f.rax;
}
long call3(long nr,long a,long b,long c){
    uint64_t buf=USER_STACK_BASE+512;
    if(nr==257){load(maps,buf,(const void *)b,strlen((const char *)b)+1);b=buf;}
    if(nr==1){load(maps,buf,(const void *)b,c);b=buf;}
    if(nr==0 || nr==16){
        long rc=dispatch(nr,a,nr==0?buf:(uint64_t)b,nr==16?buf:(uint64_t)c);
        if(rc>=0) assert(rd(maps,buf,(void *)(nr==0?b:c),nr==0?(size_t)rc:8));
        return rc;
    }
    return dispatch(nr,a,b,c);
}
void user_session_enter(const struct user_frame *frame){
    assert(active);f=*frame;opcode=0;used=0;
    for(unsigned i=0;i<nm;i++) if(maps[i].flags&USER_X){
        for(size_t j=1;j<maps[i].n;j++) if(maps[i].p[j-1]==15 && maps[i].p[j]==5){
            opcode=maps[i].base+j-1;break;
        }
    }
    assert(opcode);
    if(app==4){assert(!user_task_fault(&f,6));return;} /* real fault, not SYSCALL */
    uint64_t *words=ptr(f.rsp,40);
    char *args[]={"test","note",NULL};
    assert(words[0]==(app?2u:1u) && !words[words[0]+1]);
    assert(dispatch(999,0,0,0)==-38);
    f.rax=4;assert(user_trap(&f,1) && (long)f.rax==-38);
    assert(dispatch(16,1,0x5413,opcode)==-14);
    if(app){
        assert(!strcmp(ptr(words[2],5),"note"));
        assert(dispatch(257,-100,words[2],1)==-13);
        assert(dispatch(257,-100,words[1],0)==-2);
        assert(dispatch(257,-100,words[2],0)==3);
        assert(dispatch(0,3,INPUT89,1)==-14);
        assert(dispatch(0,3,USER_TOP,1)==-14);
        assert(dispatch(1,3,USER_STACK_BASE,1)==-9);
        assert(dispatch(8,3,-1,0)==-22 && dispatch(8,3,0,1)==0);
        assert(dispatch(3,3,0,0)==0 && dispatch(3,3,0,0)==-9);
    }else assert(dispatch(257,-100,words[1],0)==-2);
    int rc=app==1?gitblob(2,args):app==2?preview(2,args):probe(1,args);
    assert(!rc);
    if(app==1) assert(!strcmp(output,"ce013625030ba8dba906f756967f9e9ca394464a\n"));
    if(app==2) assert(!strcmp(output,"nview | read only\nhello\n[end]\n"));
    if(!app) assert(strstr(output,"Terminal: 80x25"));
    f.rip=opcode;f.rax=60;f.rdi=rc;assert(!user_task_fault(&f,6) && !active);
}
int main(int argc,char **argv){
    assert(argc==6);
    struct user_backend ops={mk,drop,map,load,rd,activate,pc,tick};
    /* Inspect the controlled test fixture, then corrupt its relocation. */
    FILE *fixture=fopen(argv[5],"rb");assert(fixture);
    static _Alignas(8) unsigned char pie[65536];
    size_t size=fread(pie,1,sizeof pie,fixture);fclose(fixture);
    Elf64_Ehdr *eh=(void*)pie;
    Elf64_Shdr *sh=(void*)(pie+eh->e_shoff);
    Elf64_Rela *rel=NULL;
    for(unsigned i=0;i<eh->e_shnum;i++) if(sh[i].sh_type==SHT_RELA){
        assert(sh[i].sh_size==sizeof *rel);
        rel=(void*)(pie+sh[i].sh_offset);
    }
    struct info89 info;
    assert(rel && linux813(pie,size,&ops,mk(),&info));
    uint64_t ref;
    memcpy(&ref,ptr(USER_BASE+rel->r_offset,8),8);
    assert(!strcmp(ptr(ref,9),"relative"));
    drop(maps);
    rel->r_info=R_X86_64_GLOB_DAT;
    assert(!linux813(pie,size,NULL,NULL,&info));
    rel->r_info=R_X86_64_RELATIVE;
    rel->r_offset=0;
    assert(!linux813(pie,size,NULL,NULL,&info));
    puts("PASS: PIE relative pointer, rejected symbol binding and read-only target");
    user_set_copyout813(copyout);
    assert(user_tasks_init(&ops));
    for(app=0;app<=4;app++){
        FILE *fp=fopen(argv[app==4?1:app+1],"rb");assert(fp);
        static unsigned char img[524288];
        size_t n=fread(img,1,sizeof img,fp);fclose(fp);
        struct info89 info;
        if(app==3){assert(!linux813(img,n,NULL,NULL,&info));continue;} /* native nread */
        assert(linux813(img,n,NULL,NULL,&info) && !native89(img,n,NULL,NULL,&info));
        assert(!linux813(img,60,NULL,NULL,&info));
        struct args89 a={.count=1,.argv={"test","note"},.compat813=true};
        if(app){a.count=2;a.file="note";a.bytes="hello\n";a.size=6;}
        uint64_t id;struct user_task_info task;
        assert(spawn89(img,n,&a,&id) && user_tasks_run(30));
        assert(user_task_snapshot(&task,1)==1 && task.state==USER_EXITED && task.status==(app==4?-134:0));
        assert(user_task_reap(id) && !nm);
    }
    puts("PASS: ELF admission, stack, syscall dispatch, read-only grants, output, fault isolation and reap");
}

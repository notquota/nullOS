/* Offline kernel tests. Use the real page tables but don't install CR3. */
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "kernel/process/native.h"
#include "kernel/arch/x86_64/user_mode.h"
#include "kernel/process/user_space.c"
static int pages,limit=500;
static bool alloc9(uint64_t *p){
    if(pages>=limit) return false;
    void *v=aligned_alloc(4096,4096);
    assert(v);*p=(uintptr_t)v;pages++;return true;
}
static void free9(uint64_t p){free((void *)(uintptr_t)p);pages--;}
static void *alias9(uint64_t p){return (void *)(uintptr_t)p;}
static void act9(void *p){current=p;}
static void pc9(char ch){(void)ch;}
static void tick9(void){}
static int key9(void){return 'x';}
_Noreturn void kernel_panic(const char *msg){fprintf(stderr,"%s\n",msg);abort();}
bool user_mode_ready(void){return true;}
bool user_mode_build_frame(uintptr_t ip,uintptr_t sp,struct user_mode_frame *f){
    *f=(struct user_mode_frame){ip,0x1b,0x202,sp,0x23};return true;
}
static struct user_frame frame;
static uint64_t opcode;
static int round9;
static bool issue(long nr,long a,long b,long c){
    frame.rax=nr;frame.rdi=a;frame.rsi=b;frame.rdx=c;
    frame.rip=opcode;frame.r10=0;return user_task_fault(&frame,6);
}
static long call(long nr,long a,long b,long c){
    assert(issue(nr,a,b,c));return (long)frame.rax;
}
static struct io9 out;
void user_session_enter(const struct user_frame *f){
    frame=*f;
    uint8_t page[4096];
    opcode=0;
    assert(read_user(current,frame.rip&~4095ull,page,4096));
    for(unsigned i=1;i<4096;i++) if(page[i-1]==15 && page[i]==5){
        opcode=(frame.rip&~4095ull)+i-1;break;
    }
    assert(opcode);
    const uint64_t buf=USER_STACK_BASE+4094,addr=USER_STACK_BASE+64;
    struct space *parent=current;
    assert(live_write(current,addr,"note",5));
    assert(!live_write(current,opcode,"x",1));
    assert(call(0,0,buf,1)==1);
    assert(call(257,-100,addr,578)==3);
    assert(call(32,3,0,0)==4);
    assert(call(1,4,addr,4)==4);
    assert(call(8,3,0,1)==4);
    assert(call(8,4,0,0)==0);
    assert(call(0,3,buf,4)==4);
    assert(read_user(current,buf,page,4) && !memcmp(page,"note",4));
    assert(call(5,3,buf,0)==0);
    uint64_t st[18];assert(read_user(current,buf,st,sizeof st) && st[6]==4);
    assert(call(63,buf,0,0)==0 && read_user(current,buf+260,page,7) && !memcmp(page,"x86_64",7));
    assert(call(72,3,0,7)==7 && call(72,7,3,0)==2);
    assert(call(17,7,buf,2)==2 && read_user(current,buf,page,2) && !memcmp(page,"no",2));
    assert(call(18,7,addr,2)==2 && call(8,3,0,1)==4);
    assert(call(3,7,0,0)==0 && call(17,1,buf,1)==-29);
    uint64_t vec[]={addr,2,addr+2,2};
    assert(live_write(current,buf,vec,sizeof vec));
    assert(call(8,3,0,0)==0 && call(20,4,buf,2)==4);
    assert(live_write(current,addr,"xxxx",4));
    assert(call(8,4,0,0)==0 && call(19,3,buf,2)==4);
    assert(read_user(current,addr,page,4) && !memcmp(page,"note",4));
    assert(call(19,3,buf,1025)==-22 && call(20,4,0,1)==-14);
    vec[2]=0;
    assert(live_write(current,buf,vec,sizeof vec));
    assert(call(8,3,0,0)==0 && call(20,3,buf,2)==2);
    assert(call(8,4,OUT9,0)==OUT9 && call(1,4,buf,1)==-27);
    assert(call(3,3,0,0)==0 && call(3,4,0,0)==0);
    assert(call(22,opcode,0,0)==-14);
    assert(call(22,buf,0,0)==0);
    int ends[2];assert(read_user(current,buf,ends,8) && ends[0]==3 && ends[1]==4);
    assert(call(0,3,buf,10)==-11);
    int was=pages;
    limit=pages+6;assert(call(57,0,0,0)==-12 && pages==was);limit=500;
    long child=call(57,0,0,0);assert(child>0);
    assert(call(3,4,0,0)==0);
    assert(call(61,child,buf,1)==0);
    assert(call(61,child,buf,0)==0 && current!=parent);
    if(round9==1){assert(!user_trap(&frame,0) && !current);return;}
    assert(call(39,0,0,0)==child && call(57,0,0,0)==-11);
    assert(live_write(current,addr,"word",4));
    assert(call(3,3,0,0)==0 && call(1,4,addr,4)==4);
    assert(issue(60,17,0,0) && current==parent);
    assert(frame.rax==61 && frame.rip==opcode);
    assert(call(61,child,buf,0)==child);
    int status;assert(read_user(current,buf,&status,4) && status==17*256);
    assert(call(61,child,buf,0)==-10);
    assert(read_user(current,addr,page,4) && !memcmp(page,"note",4));
    assert(call(0,3,buf,12)==4 && read_user(current,buf,page,4) && !memcmp(page,"word",4));
    assert(call(0,3,buf,12)==0);
    assert(!issue(60,0,0,0) && !current);
}
int main(int argc,char **argv){
    assert(argc==4);
    struct user_backend b={create_space,destroy_space,map_zero,load,read_user,act9,pc9,tick9};
    phys=(struct user_phys_ops){alloc9,free9,alias9};
    assert(allocate_page(&kernel_cr3));
    user_set_copyout813(live_write);user_set_clone9(clone9);assert(user_tasks_init(&b));
    for(round9=0;round9<3;round9++){
        FILE *fp=fopen(argv[round9+1],"rb");assert(fp);
        unsigned char image[65536];size_t n=fread(image,1,sizeof image,fp);fclose(fp);
        struct args89 args={.count=2,.argv={"io9","note"},.compat813=true,.file="note",.out=&out,.getkey=key9};
        uint64_t id;
        assert(spawn89(image,n,&args,&id) && user_tasks_run(1));
        if(round9==1) assert(user_task_stop(id));
        assert(user_task_reap(id) && pages==1 && out.size==4 && !memcmp(out.data,"note",4));
    }
    free9(kernel_cr3);
    puts("PASS: ELF mapping, output, TTY, descriptor sharing, failed clone cleanup, fork isolation, pipe EOF, wait and timeout");
}

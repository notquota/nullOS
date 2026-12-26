/* Invoked after session validation. Only the existing administrator shell may
 * launch programs. A file is exposed only when explicitly selected. */
#include "../process/native.h"
#include "../arch/x86_64/user_runtime.h"
#include "../mm/pageheap.h"
extern const uint8_t _binary_nread_start[],_binary_nread_end[];

static bool appFile89(struct vga_console *c,char *path)
{
    if(ancestor("/apps",path)){
        if(length(path)<=6) return false;
        char *name=path+6;
        unsigned i=0;
        while(name[i] && name[i]!='/') i++;
        if(!name[i]) return false;
        name[i]=0;
        Info85 info;
        tx85.c=c;
        bool ok=nname(name) && local85(name,&info,true);
        name[i]='/';
        if(!ok) return false;
        for(unsigned j=0;j<info.nf;j++) if(equal(info.files[j].name,name+i+1)) return true;
        return false;
    }
    return ancestor("/bin",path) && !private_file(path);
}
static void *read89(const char *path,unsigned max,unsigned *size)
{
    struct nullfs_entry file;
    if(private_file(path) || !nullfs_lookup(path,&file) || file.type!=NULLFS_FILE || file.size>max) return 0;
    void *p=kvmalloc(file.size?file.size:1);
    if(!p) return 0;
    if(!nullfs_read_file(path,p,max>file.size?file.size:max,size) || *size!=file.size){
        kvfree(p);return 0;
    }
    return p;
}
#include "io9.inc"
static bool wait89(struct vga_console *c,uint64_t id,bool tty)
{
    struct user_task_info list[USER_TASK_MAX];
    bool ran=user_runtime_run(tty?3000:300);
    if(tty) c->color=term9.base;
    size_t n=user_task_snapshot(list,USER_TASK_MAX);
    for(size_t i=0;i<n;i++){
        if(list[i].id!=id) continue;
        if(list[i].state==USER_READY){
            (void)user_task_stop(id);
            print_line(c,ran?"exec: time budget reached.":"exec: runtime unavailable.");
        }else if(list[i].status<0){
            metric(c,"exec: exception vector ",(uint64_t)(-128-list[i].status));
        }else metric(c,"Exit status: ",(uint64_t)list[i].status);
        if(!user_task_reap(id)){print_line(c,"exec: use ps to check task state.");return false;}
        return ran && list[i].state==USER_EXITED && list[i].status==0;
    }
    print_line(c,"exec: task no longer present.");return false;
}
static void exec143(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args,bool detect,const void *packed,unsigned packedSize)
{
    if(uid){print_line(c,"Administrator required for native applications.");return;}
    unsigned len=length(args);
    while(len && space(args[len-1])) args[--len]=0;
    char *tail=split(args);
    if(!*args || (probe && *tail)){
        if(compat){print_line(c,probe?"lxinfo APP":"lx APP [ARGS] | lx APP --file PATH");return;}
        print_line(c,probe?"elfinfo APP":"exec APP [ARGS] | exec APP --file PATH");return;
    }
    char path[SHELL_PATH_CAPACITY],selected[SHELL_PATH_CAPACITY];
    void *image=0,*input=0;
    const void *data=_binary_nread_start;
    unsigned n=(unsigned)((uintptr_t)_binary_nread_end-(uintptr_t)_binary_nread_start);
    if(packed){data=packed;n=packedSize;}
    else if(compat || !equal(args,"nread")){
        if(!resolve_path(cwd,args,path) || (compat && !ancestor("/apps",path)) || !appFile89(c,path) ||
           !(image=read89(path,512*1024,&n))){
            print_line(c,compat?"lx: use a verified /apps/PACKAGE/APP (max 512 KiB).":"Use nread, /bin/APP or a verified /apps/PACKAGE/APP (max 512 KiB).");return;
        }
        data=image;
    }
    struct info89 info;
    if(detect && (packed || (image && ancestor("/apps",path))))
        compat=linux813(data,n,0,0,&info);
    if(!(compat?linux813:native89)(data,n,0,0,&info)){
        print_line(c,compat?"NullCompat needs static Linux x86-64 PIE. Only relative fixups supported.":"Unsupported NullOS ELF or unresolved import.");goto done;
    }
    if(probe){
        print_line(c,compat?"NullCompat | x86-64 static PIE":info.dynamic?"ELF64 x86-64 PIE  |  libnull.so":"ELF64 x86-64 static");
        metric(c,"File bytes: ",n);metric(c,"Resolved imports: ",info.imports);goto done;
    }
    struct user_task_info list[USER_TASK_MAX];
    size_t count=user_task_snapshot(list,USER_TASK_MAX);
    for(unsigned i=0;i<count;i++) if(list[i].state!=USER_EXITED){
        print_line(c,"exec: finish other ready tasks with run first.");goto done;
    }
    struct args89 launch={.count=1,.argv={args},.compat813=compat};
    while(*tail){
        char *token=tail;tail=split(tail);
        if(launch.count==ARGS89){print_line(c,"exec: too many arguments.");goto done;}
        if(compat && equal(token,"--tty")){
            launch.tty=true;launch.getkey=get9;launch.terminal=put9;continue;
        }
        if(compat && equal(token,"--out")){
            struct nullfs_entry exists;
            if(launch.count!=1 || !*tail || length(tail)>=256 || !resolve_path(cwd,tail,selected)
               || !leaf9(selected) || nullfs_lookup(selected,&exists)){
                print_line(c,"lx: --out needs a new /root/FILENAME. No overwrite.");goto done;
            }
            crypto_wipe(&output9,sizeof output9);
            launch.file=tail;launch.out=&output9;launch.argv[launch.count++]=tail;break;
        }
        if(equal(token,"--file")){
            if(launch.count!=1 || !*tail || length(tail)>=256 ||
               !resolve_path(cwd,tail,selected) || private_file(selected) ||
               !(input=read89(selected,INPUT_MAX89,&launch.size))){
                print_line(c,"exec: select one readable, non-private file up to 1 MiB.");goto done;
            }
            launch.file=tail;launch.bytes=input;
            launch.argv[launch.count++]=tail;break;
        }
        launch.argv[launch.count++]=token;
    }
    uint64_t id;
    if(!spawn89(data,n,&launch,&id)){print_line(c,compat?"lx: mapping failed or SYSCALL emulation unavailable.":"exec: cannot map program or arguments.");goto done;}
    term9.console=c;term9.base=c->color;term9.state=0;
    if(wait89(c,id,launch.tty) && launch.out) commit9(c,selected);
    if(launch.out) crypto_wipe(&output9,sizeof output9);
done:
    if(image) kvfree(image);
    if(input) kvfree(input);
}

static void execute142(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args,bool detect){
    exec143(c,cwd,uid,probe,compat,args,detect,0,0);
}
static void command89(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args){
    execute142(c,cwd,uid,probe,compat,args,false);
}
#include "launch142.inc"

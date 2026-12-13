#!/usr/bin/env python3
"""NullOS 8.10-8.13 preview, for an installed 8.9 tree.
Use python3 tools/nullos-813.py [--check | --test | --undo build-backup-813-...]
No firmware, VM images, user data, signing keys or live repository settings
are modified. The userspace/compat directory contains the SDK and README.
"""
import os, sys, shutil, tempfile, hashlib, json, subprocess
from pathlib import Path
def stop(msg): raise SystemExit(msg)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def run(root,*args):
    subprocess.run([str(x) for x in args],cwd=root,check=True,timeout=90)
def test(root):
    with tempfile.TemporaryDirectory(prefix="nullos813-lab-") as td:
        t=Path(td)
        for script in ['tools/build-813.sh','userspace/compat/packages.sh','userspace/compat/build.sh']:
            run(root,'bash','-n',script)
        run(root,sys.executable,'-B','tools/test-813.py')
        run(root,'bash','userspace/native/native.sh',t)
        run(root,'gcc','-m64','-c','userspace/hello.S','-o',t/'legacy.o')
        run(root,'ld','-m','elf_x86_64','-T','userspace/user.ld',t/'legacy.o','-o',t/'legacy')
        opts=['gcc','-m64','-std=c11','-Wall','-Wextra','-Werror','-Os']
        for src in ['kernel/process/elf.c','kernel/process/user_space.c','kernel/process/user_task.c','kernel/process/native.c',
                    'kernel/shell/commands.c','kernel/shell/help.c']:
            obj=t/(Path(src).stem+'.o')
            run(root,*opts,'-mgeneral-regs-only','-ffreestanding','-fno-pie','-fno-stack-protector',
                '-mno-red-zone','-c',src,'-o',obj)
            for line in subprocess.check_output(['nm',obj],text=True).splitlines():
                if len(line.split())==3 and line.split()[1] in ['B','b','C']:stop('Unexpected BSS: '+line)
        (t/'load.c').write_text(LOADTEST)
        (t/'model.c').write_text(MODELTEST)
        run(root,*opts,'-I.','-no-pie','-Wl,-z,noexecstack',t/'load.c','kernel/process/elf.c',
            'kernel/process/native.c','kernel/process/user_task.c',t/'libnull.so.blob.o',t/'nread.blob.o','-o',t/'loader')
        run(root,t/'loader',t/'legacy')
        run(root,*opts,'-mgeneral-regs-only','-fno-builtin','-fno-strict-aliasing',
            '-Iuserspace/native',t/'model.c','-o',t/'model')
        run(root,t/'model')
        print('PASS: freestanding compile and offline model. VirtualBox testing still required.')
def transform():
    changes={}
    for filename,hunks in PATCH.items():
        p=Path(filename)
        data=p.read_text()
        for before,after in hunks:
            if data.count(before)!=1:stop('Unexpected or patched source: '+filename+'; nothing changed.')
            data=data.replace(before,after,1)
        changes[p]=data
    for filename,src in ADDED.items():
        p=Path(filename)
        if p.exists(): stop('Refusing to replace '+filename+'. Use --test for an installed tree.')
        changes[p]=src
    return changes
def restore(b):
    for filename in PATCH:shutil.copy2(b/filename,filename)
    for filename in ADDED:
        p=Path(filename)
        if p.exists():p.unlink()
    try:Path('userspace/compat').rmdir()
    except OSError:pass
def main(argv):
    root=Path.cwd()
    if not (root/'kernel/shell/native89.inc').is_file() or not (root/'userspace/user.ld').is_file():
        stop("Run from your working NullOS 8.9 source directory.")
    files=list(map(Path,[*PATCH,*ADDED]))
    for p in files:
        if p.resolve()!=root/p or p.is_symlink():stop('Unexpected link: '+str(p))
    if argv==['--test']:
        if any(not p.is_file() for p in files):stop('8.13 sources missing. Use --check first.')
        return test(root)
    if len(argv)==2 and argv[0]=='--undo':
        b=Path(argv[1]).resolve()
        if b.parent!=root or not b.name.startswith("build-backup-813-"):stop('Use the exact backup folder.')
        old,new=json.loads((b/'manifest.json').read_text())
        for p in files:
            if sha(p)!=new[str(p)] or sha(b/p)!=old[str(p)]:stop("Edited since install or damaged backup: "+str(p))
        restore(b);print('8.9 sources restored, no VM files changed.');return
    if argv and argv!=['--check']:stop('Use --check, --test, --undo BACKUP or no options.')
    before={str(p):sha(p) for p in files}
    out=transform()
    with tempfile.TemporaryDirectory(prefix="nullos813-stage-") as td:
        stage=Path(td)
        for name in ['kernel','userspace']:shutil.copytree(name,stage/name,symlinks=True)
        (stage/'tools').mkdir()
        for name in ['tools/npkg.py','tools/repo713.py']:
            shutil.copyfile(name,stage/name)
        for p,src in out.items():
            if (stage/p).resolve()!=stage/p:stop("Unexpected staged link.")
            (stage/p).parent.mkdir(parents=True,exist_ok=True)
            (stage/p).write_text(src)
        test(stage)
        if argv:print('Preflight passed. No changes.');return
        if any(before[str(p)]!=sha(p) for p in files):stop('Sources changed while testing. Retry.')
        b=Path(tempfile.mkdtemp(prefix="build-backup-813-",dir="."))
        for filename in PATCH:
            (b/filename).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(filename,b/filename)
        (b/'manifest.json').write_text(json.dumps([before,{str(p):sha(stage/p) for p in files}]))
        try:
            for p in files:
                p.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(stage/p,p)
        except BaseException:
            restore(b);raise
        print('Installed NullOS 8.13 preview. Read userspace/compat/README.md.')
        print('Undo sources: python3 tools/nullos-813.py --undo',b.name)

PATCH={
'kernel/process/native.h':[
(r'''    unsigned count;
    const char *argv[ARGS89];
    const char *file;
    const void *bytes;
    unsigned size;
};
struct info89 {
    uint64_t entry;
    unsigned imports;
    bool dynamic;
};
/* Null backend = inspect and validate only. Boot kernel, serialized launches. */
bool native89(const void *,size_t,const struct user_backend *,void *,struct info89 *);
bool stack89(const struct args89 *,const struct user_backend *,void *,uint64_t *);
bool spawn89(const void *,size_t,const struct args89 *,uint64_t *);
#endif
''',r'''    unsigned count;
    const char *argv[ARGS89];
    const char *file;
    const void *bytes;
    unsigned size;
    bool compat813;
};
struct info89 {
    uint64_t entry;
    unsigned imports;
    bool dynamic;
};
/* Null backend = inspect and validate only. Boot kernel, serialized launches. */
bool linux813(const void *,size_t,const struct user_backend *,void *,struct info89 *);
bool native89(const void *,size_t,const struct user_backend *,void *,struct info89 *);
bool stack89(const struct args89 *,const struct user_backend *,void *,uint64_t *);
bool spawn89(const void *,size_t,const struct args89 *,uint64_t *);
#endif
'''),
],
'kernel/process/native.c':[
(r'''           (a->size && !b->load(space,INPUT89+sizeof hdr,a->bytes,a->size))) return false;
    }
    *rsp=base;
    return true;
}
''',r'''           (a->size && !b->load(space,INPUT89+sizeof hdr,a->bytes,a->size))) return false;
    }
    *rsp=base;
    return true;
}

/* Explicit opt-in Linux ABI: no interpreter, TLS, init arrays, dynamic
 * dependencies or relocations. Only inert linker metadata is accepted. */
bool linux813(const void *image,size_t n,const struct user_backend *b,void *space,struct info89 *out)
{
    const uint8_t *p=image;
    if(!p || !out || n>512*1024 || !elf_parse_pie(p,n,&app89.plan,USER_BASE,false)) return false;
    app89.data=p;app89.bias=USER_BASE;
    bool found=false;
    for(unsigned i=0;i<le89(p+56,2);i++){
        const uint8_t *h=p+le89(p+32,8)+56*i;
        if(le89(h,4)!=2) continue;
        uint64_t len=le89(h+32,8);
        if(found || !len || len>2048 || len%16 || len>le89(h+40,8)) return false;
        found=true;
        const uint8_t *d=view89(&app89,le89(h+16,8),len);
        if(!d || (uint64_t)(d-p)!=le89(h+8,8)) return false;
        bool end=false;
        for(unsigned j=0;j<len;j+=16){
            uint64_t tag=le89(d+j,8),value=le89(d+j+8,8);
            if(!tag){end=true;break;}
            if(tag==4 || tag==5 || tag==6 || tag==10 || tag==11 || tag==0x6ffffef5) continue;
            if((tag==21 && !value) || (tag==0x6ffffffb && value==0x8000000)) continue;
            return false;
        }
        if(!end) return false;
    }
    *out=(struct info89){.entry=app89.plan.entry};
    return map89(&app89,b,space);
}
'''),
],
'kernel/process/user_space.c':[
(r'''static bool transfer(
    struct space *s,
    uint64_t address,
    void *buffer,
    size_t size,
    bool to_user
)
{
    if (!s ||
        !s->used ||
        (to_user && s == current) ||
        (!buffer && size) ||
        !bounds(address, size)) {

        return false;
    }
''',r'''static bool transfer(
    struct space *s,
    uint64_t address,
    void *buffer,
    size_t size,
    bool to_user, bool live
)
{
    if (!s ||
        !s->used ||
        (to_user && (live != (s == current))) ||
        (!buffer && size) ||
        !bounds(address, size)) {

        return false;
    }
'''),
(r'''                != (PAGE_PRESENT | PAGE_USER)) {

            return false;
        }

        size_t offset =
            (size_t)(address & 4095);

        size_t count = PAGE_SIZE - offset;

''',r'''                != (PAGE_PRESENT | PAGE_USER)) {

            return false;
        }

        if (live && !(*entry & PAGE_WRITE)) return false;
        size_t offset =
            (size_t)(address & 4095);

        size_t count = PAGE_SIZE - offset;

'''),
(r'''    return transfer(
        handle,
        address,
        (void *)buffer,
        size,
        true
    );
}

static bool read_user(
    void *handle,
''',r'''    return transfer(
        handle,
        address,
        (void *)buffer,
        size,
        true, false
    );
}

static bool read_user(
    void *handle,
'''),
(r'''    return transfer(
        handle,
        address,
        buffer,
        size,
        false
    );
}

static void save_cpu_state(struct space *s)
{
    __asm__ volatile(
''',r'''    return transfer(
        handle,
        address,
        buffer,
        size,
        false, false
    );
}

static bool live_write(void *s,uint64_t va,const void *data,size_t n)
{
    return transfer(s,va,(void *)data,n,true,true);
}

static void save_cpu_state(struct space *s)
{
    __asm__ volatile(
'''),
(r'''        :
        : "r"(cr4)
        : "memory"
    );

    *out = (struct user_backend){
        .create = create_space,
        .destroy = destroy_space,
        .map_zero = map_zero,
        .load = load,
''',r'''        :
        : "r"(cr4)
        : "memory"
    );

    /* Do not enable opcode emulation if the CPU is using native SYSCALL. */
    if (!(efer & 1)) user_set_copyout813(live_write);
    *out = (struct user_backend){
        .create = create_space,
        .destroy = destroy_space,
        .map_zero = map_zero,
        .load = load,
'''),
],
'kernel/process/user_task.h':[
(r'''    void (*putc)(char);

    void (*timer_tick_eoi)(void);
};

bool user_tasks_init(
    const struct user_backend *
);

bool user_task_spawn(
''',r'''    void (*putc)(char);

    void (*timer_tick_eoi)(void);
};

typedef bool (*copyout813_fn)(void *,uint64_t,const void *,size_t);
void user_set_copyout813(copyout813_fn fn);

bool user_tasks_init(
    const struct user_backend *
);

bool user_task_spawn(
'''),
],
'kernel/process/user_task.c':[
(r'''    struct user_task_info info;

    struct user_frame frame;

    void *space;
    bool input;
};

static struct task tasks[USER_TASK_MAX]
    DATA = {0};

''',r'''    struct user_task_info info;

    struct user_frame frame;

    void *space;
    bool input,compat813,opened;
    unsigned bytes,printed;
    uint64_t offset;
};

static struct task tasks[USER_TASK_MAX]
    DATA = {0};

'''),
(r'''
static unsigned ticks DATA = 0;
static unsigned remaining DATA = 0;

static bool ready DATA = false;

extern void user_session_enter(
    const struct user_frame *
);

''',r'''
static unsigned ticks DATA = 0;
static unsigned remaining DATA = 0;

static bool ready DATA = false;

static copyout813_fn copyout813 DATA=0;
void user_set_copyout813(copyout813_fn fn)
{
    if(!ready) copyout813=fn;
}

extern void user_session_enter(
    const struct user_frame *
);

'''),
(r'''    if (!space)
        return false;

    struct info89 info;
    uint64_t stack;
    if(!native89(image,size,&ops,space,&info) || !stack89(args,&ops,space,&stack)) goto fail;

    struct user_mode_frame entry;

    if (!user_mode_build_frame(
            info.entry,
''',r'''    if (!space)
        return false;

    struct info89 info;
    uint64_t stack;
    if(args->compat813 && !copyout813) goto fail;
    if(!(args->compat813?linux813:native89)(image,size,&ops,space,&info) || !stack89(args,&ops,space,&stack)) goto fail;

    struct user_mode_frame entry;

    if (!user_mode_build_frame(
            info.entry,
'''),
(r'''    t->frame.rsp = entry.rsp;
    t->frame.ss = entry.ss;

    t->space = space;
    t->input = args->file!=0;

    t->info.id = next_id++;

    size_t n = 0;

''',r'''    t->frame.rsp = entry.rsp;
    t->frame.ss = entry.ss;

    t->space = space;
    t->input = args->file!=0;
    t->compat813=args->compat813;
    t->bytes=args->size;

    t->info.id = next_id++;

    size_t n = 0;

'''),
(r'''        (frame->cs & 3) != 3) {

        kernel_panic("Unexpected user syscall");
    }

    switch (frame->rax) {
        case SYS_WRITE:

            frame->rax = (uint64_t)sys_write(
                frame->rdi,
''',r'''        (frame->cs & 3) != 3) {

        kernel_panic("Unexpected user syscall");
    }

    if(active->compat813){frame->rax=(uint64_t)-38;return true;}
    switch (frame->rax) {
        case SYS_WRITE:

            frame->rax = (uint64_t)sys_write(
                frame->rdi,
'''),
(r'''    }

    return true;
}

/*
 * Called by the future Ring 3 exception adapter.
 */
bool user_task_fault(
    struct user_frame *frame,
    unsigned vector
)
{
''',r'''    }

    return true;
}

#include "compat813.inc"
bool user_task_fault(
    struct user_frame *frame,
    unsigned vector
)
{
'''),
(r'''        vector > 31) {

        kernel_panic("Unexpected user exception frame");
    }

    active->info.status =
        -128 - (int64_t)vector;

    return switch_task(frame, true);
}''',r'''        vector > 31) {

        kernel_panic("Unexpected user exception frame");
    }

    /* SYSCALL with SCE disabled faults at the opcode; never swallow other #UDs. */
    uint8_t op[2];
    if(vector==6 && active->compat813 &&
       ops.read(active->space,frame->rip,op,2) && op[0]==15 && op[1]==5)
        return lx_resume(frame);

    active->info.status =
        -128 - (int64_t)vector;

    return switch_task(frame, true);
}'''),
],
'kernel/shell/native89.inc':[
(r'''        if(!user_task_reap(id)) print_line(c,"exec: use ps to check task state.");
        return;
    }
    print_line(c,"exec: task no longer present.");
}
static void command89(struct vga_console *c,char *cwd,unsigned uid,bool probe,char *args)
{
    if(uid){print_line(c,"Administrator required for native applications.");return;}
    unsigned len=length(args);
    while(len && space(args[len-1])) args[--len]=0;
    char *tail=split(args);
    if(!*args || (probe && *tail)){
        print_line(c,probe?"elfinfo APP":"exec APP [ARGS] | exec APP --file PATH");return;
    }
    char path[SHELL_PATH_CAPACITY],selected[SHELL_PATH_CAPACITY];
    void *image=0,*input=0;
    const void *data=_binary_nread_start;
    unsigned n=(unsigned)((uintptr_t)_binary_nread_end-(uintptr_t)_binary_nread_start);
    if(!equal(args,"nread")){
        if(!resolve_path(cwd,args,path) || !appFile89(c,path) ||
           !(image=read89(path,512*1024,&n))){
            print_line(c,"Use nread, /bin/APP or a verified /apps/PACKAGE/APP (max 512 KiB).");return;
        }
        data=image;
    }
    struct info89 info;
    if(!native89(data,n,0,0,&info)){
        print_line(c,"Unsupported NullOS ELF or unresolved import.");goto done;
    }
    if(probe){
        print_line(c,info.dynamic?"ELF64 x86-64 PIE  |  libnull.so":"ELF64 x86-64 static");
        metric(c,"File bytes: ",n);metric(c,"Resolved imports: ",info.imports);goto done;
    }
    struct user_task_info list[USER_TASK_MAX];
    size_t count=user_task_snapshot(list,USER_TASK_MAX);
    for(unsigned i=0;i<count;i++) if(list[i].state!=USER_EXITED){
        print_line(c,"exec: finish other ready tasks with run first.");goto done;
    }
    struct args89 launch={.count=1,.argv={args}};
    while(*tail){
        char *token=tail;tail=split(tail);
        if(launch.count==ARGS89){print_line(c,"exec: too many arguments.");goto done;}
        if(equal(token,"--file")){
            if(launch.count!=1 || !*tail || length(tail)>=256 ||
''',r'''        if(!user_task_reap(id)) print_line(c,"exec: use ps to check task state.");
        return;
    }
    print_line(c,"exec: task no longer present.");
}
static void command89(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args)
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
    if(compat || !equal(args,"nread")){
        if(!resolve_path(cwd,args,path) || (compat && !ancestor("/apps",path)) || !appFile89(c,path) ||
           !(image=read89(path,512*1024,&n))){
            print_line(c,compat?"lx: use a verified /apps/PACKAGE/APP (max 512 KiB).":"Use nread, /bin/APP or a verified /apps/PACKAGE/APP (max 512 KiB).");return;
        }
        data=image;
    }
    struct info89 info;
    if(!(compat?linux813:native89)(data,n,0,0,&info)){
        print_line(c,compat?"NullCompat: expected relocation-free Linux x86-64 PIE.":"Unsupported NullOS ELF or unresolved import.");goto done;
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
        if(equal(token,"--file")){
            if(launch.count!=1 || !*tail || length(tail)>=256 ||
'''),
(r'''            launch.argv[launch.count++]=tail;break;
        }
        launch.argv[launch.count++]=token;
    }
    uint64_t id;
    if(!spawn89(data,n,&launch,&id)){print_line(c,"exec: cannot map program or arguments.");goto done;}
    wait89(c,id);
done:
    if(image) kvfree(image);
    if(input) kvfree(input);
}
''',r'''            launch.argv[launch.count++]=tail;break;
        }
        launch.argv[launch.count++]=token;
    }
    uint64_t id;
    if(!spawn89(data,n,&launch,&id)){print_line(c,compat?"lx: mapping failed or SYSCALL emulation unavailable.":"exec: cannot map program or arguments.");goto done;}
    wait89(c,id);
done:
    if(image) kvfree(image);
    if(input) kvfree(input);
}
'''),
],
'kernel/shell/ast.inc':[
(r'''    if(equal(arg,"config")) {ast_config(c,s,cfg,rest);return;}
    if(equal(arg,"drivers")) {ast_drivers(c,rest);return;}
    if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
    if(*rest) {ast_reference(c,arg);return;}
    if(equal(arg,"version") || equal(arg,"--version")) {
        print_line(c,"AST 1.4  |  NullOS 8.9  |  net 7.13  |  x86_64");
    } else if(equal(arg,"info")) {
        ast_heading(c,"NullOS x86_64");
        if(cfg) {vga_write(c,"Host: ");print_line(c,cfg->hostname);}
        vga_write(c,"User: ");print_line(c,s->name);
        metric(c,"UID:  ",s->uid);
''',r'''    if(equal(arg,"config")) {ast_config(c,s,cfg,rest);return;}
    if(equal(arg,"drivers")) {ast_drivers(c,rest);return;}
    if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
    if(*rest) {ast_reference(c,arg);return;}
    if(equal(arg,"version") || equal(arg,"--version")) {
        print_line(c,"AST 1.5  |  NullOS 8.13  |  net 7.13  |  x86_64");
    } else if(equal(arg,"info")) {
        ast_heading(c,"NullOS x86_64");
        if(cfg) {vga_write(c,"Host: ");print_line(c,cfg->hostname);}
        vga_write(c,"User: ");print_line(c,s->name);
        metric(c,"UID:  ",s->uid);
'''),
],
'kernel/shell/commands.c':[
(r'''        return true;

    char *argument = split(line);
    if (equal(line,"logout") && !*argument) return false;
    if (session->must_change) {print_line(console,"Change administrator password first.");return true;}
    if(equal(line,"exec") || equal(line,"elfinfo")){
        command89(console,cwd,session->uid,equal(line,"elfinfo"),argument);
        return true;
    }
    if(equal(line,"nano") || equal(line,"nulledit")){
        editor8(console,cwd,session,cfg,argument);
        return true;
''',r'''        return true;

    char *argument = split(line);
    if (equal(line,"logout") && !*argument) return false;
    if (session->must_change) {print_line(console,"Change administrator password first.");return true;}
    if(equal(line,"exec") || equal(line,"elfinfo") || equal(line,"lx") || equal(line,"lxinfo")){
        command89(console,cwd,session->uid,equal(line,"elfinfo") || equal(line,"lxinfo"),
                  equal(line,"lx") || equal(line,"lxinfo"),argument);
        return true;
    }
    if(equal(line,"nano") || equal(line,"nulledit")){
        editor8(console,cwd,session,cfg,argument);
        return true;
'''),
],
'kernel/shell/help.c':[
(r'''    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update","Refresh the signed repository catalog."},
    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Processes","elfinfo","elfinfo APP","Check static or native PIE imports without running."},
    {"Processes","exec","exec APP [ARGS]","Launch a native program, wait and reap."},
    {"Processes","exec","exec nread --file PATH","Grant one read-only file snapshot and count bytes."},
    {"Text","nano","nano FILE","NullEdit: ^O save, ^X exit, ^W find. Root: /etc/nullos.conf"},
    {"Files","ls","ls [-la] [PATH]","List entries; -a includes dotfiles, -l shows modes."},
''',r'''    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update","Refresh the signed repository catalog."},
    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Processes","lxinfo","lxinfo APP","Check a packaged Linux static PIE."},
    {"Processes","lx","lx APP [--file PATH]","Run via NullCompat with optional read-only input."},
    {"Processes","elfinfo","elfinfo APP","Check static or native PIE imports without running."},
    {"Processes","exec","exec APP [ARGS]","Launch a native program, wait and reap."},
    {"Processes","exec","exec nread --file PATH","Grant one read-only file snapshot and count bytes."},
    {"Text","nano","nano FILE","NullEdit: ^O save, ^X exit, ^W find. Root: /etc/nullos.conf"},
    {"Files","ls","ls [-la] [PATH]","List entries; -a includes dotfiles, -l shows modes."},
'''),
],
}
ADDED={
'kernel/process/compat813.inc':r'''/* Linux x86-64 subset. No backing filesystem handles: fd 3 refers only
 * to a snapshot chosen by the administrator at launch. */
static int64_t lx_open(uint64_t path,uint64_t flags)
{
    if(flags & ~UINT64_C(0x80000)) return -13; /* O_RDONLY, optional O_CLOEXEC */
    if(!active->input) return -2;
    for(unsigned i=0;i<256;i++){
        char a,b;
        if(!ops.read(active->space,path+i,&a,1) ||
           !ops.read(active->space,INPUT89+8+i,&b,1)) return -14;
        if(a!=b) return -2;
        if(!a){
            if(active->opened) return -24;
            active->opened=true;active->offset=0;
            return 3;
        }
    }
    return -36;
}
static int64_t lx_call(uint64_t nr,uint64_t a,uint64_t b,uint64_t c)
{
    uint8_t buf[512];
    switch(nr){
    case 0: /* read */
        if(a!=3 || !active->opened) return -9;
        if(active->offset>=active->bytes || !c) return 0;
        if(c>sizeof buf) c=sizeof buf;
        if(c>active->bytes-active->offset) c=active->bytes-active->offset;
        if(!ops.read(active->space,INPUT89+264+active->offset,buf,c) ||
           !copyout813(active->space,b,buf,c)) return -14;
        active->offset+=c;
        return (int64_t)c;
    case 1: { /* write */
        if(a!=1 && a!=2) return -9;
        if(!c) return 0;
        if(active->printed>=8192) return -27;
        if(c>WRITE_MAX) c=WRITE_MAX;
        if(c>8192-active->printed) c=8192-active->printed;
        int64_t n=sys_write(b,c);
        if(n>0) active->printed+=(unsigned)n;
        return n;
    }
    case 2: return lx_open(a,b);
    case 3:
        if(a!=3 || !active->opened) return -9;
        active->opened=false;return 0;
    case 8: {
        if(a!=3 || !active->opened) return -9;
        if(c>2) return -22;
        int64_t base=c==0?0:(c==1?active->offset:active->bytes);
        int64_t delta=(int64_t)b;
        if(delta < -base || delta>INT64_MAX-base) return -22;
        active->offset=base+delta;
        return base+delta;
    }
    case 16: {
        if(a!=1 && a!=2) return -9;
        if(b!=0x5413) return -25; /* TIOCGWINSZ, VGA cells */
        const uint16_t dims[4]={25,80,0,0};
        return copyout813(active->space,c,dims,sizeof dims)?0:-14;
    }
    case 39: case 186: return (int64_t)active->info.id;
    case 257:
        return (int32_t)a==-100?lx_open(b,c):-9;
    default: return -38; /* ENOSYS */
    }
}

static bool lx_resume(struct user_frame *f)
{
    f->rip+=2;f->rcx=f->rip;f->r11=f->rflags;
    if(f->rax==60 || f->rax==231){
        active->info.status=f->rdi & 255;
        return switch_task(f,true);
    }
    if(f->rax==24){ f->rax=0;return switch_task(f,false); }
    f->rax=(uint64_t)lx_call(f->rax,f->rdi,f->rsi,f->rdx);
    return true;
}
''',
'tools/npkg_import.py':r'''#!/usr/bin/env python3
"""Select regular files from a Debian or Arch archive. Never install to the host."""
import argparse,io,re,subprocess,tarfile,tempfile
from pathlib import Path
import npkg
from npkg import need
CAP=64*1024*1024
EXT=('', '.gz','.xz','.bz2','.zst')

def deb(raw):
    need(raw.startswith(b'!<arch>\n'),'not Debian ar')
    pos=8;seen={};kind=None
    while pos<len(raw):
        h=raw[pos:pos+60];pos+=60
        need(len(h)==60 and h[58:]==b'`\n' and h[48:58].strip().isdigit(),'bad ar header')
        name=h[:16].decode('ascii').rstrip().removesuffix('/')
        n=int(h[48:58])
        need(pos+n<=len(raw) and name not in seen and len(seen)<32,'invalid ar member')
        seen[name]=raw[pos:pos+n];pos+=n
        if n&1:
            need(raw[pos:pos+1]==b'\n','bad ar padding');pos+=1
        if name.startswith('data.tar'):
            need(kind is None and name[8:] in EXT,'duplicate/unknown data tar')
            kind=name
    need(seen.get('debian-binary')==b'2.0\n' and kind and
         sum('control.tar'+x in seen for x in EXT)==1,'missing Debian metadata')
    return seen[kind],kind[8:]

def expand(payload,ext):
    if not ext: return payload
    cmd={'.gz':['gzip','-dc'],'.xz':['xz','-dc','--memlimit-decompress=96MiB'],
         '.bz2':['bzip2','-dc'],'.zst':['zstd','-qdc','-M96MB']}[ext]
    with tempfile.TemporaryFile() as stream:
        stream.write(payload);stream.seek(0)
        with subprocess.Popen(cmd,stdin=stream,stdout=subprocess.PIPE) as p:
            data=p.stdout.read(2*CAP+1)
            if len(data)>2*CAP:
                p.kill();raise ValueError('expanded archive exceeds 128 MiB')
            need(p.wait()==0,'decompression failed')
            return data

def clean(path):
    while path.startswith('./'): path=path[2:]
    need(0<len(path)<=512 and '\\' not in path and
         all(ord(x)>=32 for x in path) and not any(
             x in ('','.','..') for x in path.split('/')),'invalid member path')
    return path

def select(src,members):
    wanted={clean(x) for x in members}
    need(len(wanted)==len(members) and 1<=len(wanted)<=16,'choose 1..16 distinct files')
    raw=npkg.read2(src,CAP)
    arch=src.suffix!='.deb'
    if arch:
        need(any(src.name.endswith('.pkg.tar'+x) for x in EXT),'expected .deb or .pkg.tar[.gz/.xz/.bz2/.zst]')
        payload,ext=raw,src.name.rsplit('.pkg.tar',1)[1]
    else: payload,ext=deb(raw)
    files={};seen=set();total=0;metadata=False
    with tarfile.open(fileobj=io.BytesIO(expand(payload,ext)),mode='r:') as tar:
        for index,entry in enumerate(tar):
            need(index<32768 and entry.size>=0,'invalid archive size')
            if entry.isdir() and entry.name in ('.','./'): continue
            path=clean(entry.name)
            need(path not in seen,'duplicate member: '+path)
            seen.add(path)
            regular=entry.type in (tarfile.REGTYPE,tarfile.AREGTYPE) and entry.sparse is None
            if arch and path=='.PKGINFO':
                metadata=regular and entry.size>0
            if path not in wanted: continue
            leaf=path.split('/')[-1];total+=entry.size
            need(regular and npkg.valid(leaf,False) and leaf not in files,'not a unique regular file: '+path)
            need(total<=npkg.MAXDATA,'selected data exceeds 8 MiB')
            with tar.extractfile(entry) as stream:
                data=stream.read(entry.size+1)
            need(len(data)==entry.size,'truncated data')
            files[leaf]=data
    need(not arch or metadata,'missing .PKGINFO')
    need(len(files)==len(wanted),'missing requested file')
    return files

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--name',required=True);p.add_argument('--revision',type=int,required=True)
    p.add_argument('--member',action='append',required=True)
    p.add_argument('--requires',action='append',default=[],metavar='PACKAGE:MIN')
    a=p.parse_args();deps={}
    for spec in a.requires:
        key,rev=spec.split(':')
        need(key not in deps,'duplicate requirement');deps[key]=int(rev)
    files=select(a.source,a.member)
    blob=npkg.pack2(a.name,a.revision,files,deps)
    npkg.unpack2(blob)
    with a.output.open('xb') as out: out.write(blob)
    print('Imported',a.source.name,'->',a.output.name,', '.join(files))

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,tarfile.TarError,EOFError) as e:raise SystemExit('Import failed: '+str(e))
''',
'tools/build-813.sh':r'''#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
serial=${1:?usage: bash tools/build-813.sh NEW_SERIAL [extra.npkg ...]}
shift
if ! [[ $serial =~ ^[1-9][0-9]{0,9}$ ]] || ((serial<2 || serial>4294967295)); then
    echo "Invalid release serial" >&2; exit 1
fi
test -f "$HOME/.config/nullos/release713.pem" || {
    echo "Missing your existing 7.13 signing key. Do not replace it." >&2; exit 1; }
out=build-813-$serial
mkdir "$out"
bash userspace/compat/packages.sh "$out" "$serial"
bash tools/build.sh "$out" 1024
bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-8.13.iso"
python3 tools/npkg.py bundle "$serial" "$out/NullOS-8.13.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$@"
''',
'tools/test-813.py':r'''"""Offline compatibility and package tests, x86-64 Linux build host only."""
import io, subprocess as sp, sys, tarfile, tempfile
from pathlib import Path
import npkg, npkg_import

def run(*cmd):
    sp.run(cmd,check=True,timeout=60)
def get(*cmd):
    return sp.check_output(cmd,timeout=15)
def bad(fn,*args):
    try: fn(*args)
    except (ValueError,tarfile.TarError): return
    raise AssertionError('bad input accepted')

def suite(d):
    run('bash','userspace/compat/packages.sh',d)
    probe=d/'lprobe';git=d/'hash-object';view=d/'nview'
    assert b'getpid + yield + write OK' in get(probe)
    note=d/'note'
    for n in (0,1,47,48,49,55,56,63,64,65,511,512,513,4096,1048576):
        note.write_bytes((bytes(range(256))*(n//256+1))[:n])
        # Keep the reference outside the project's repository.
        expected=sp.check_output(['git','hash-object','--no-filters',note],cwd=d,timeout=15)
        assert get(git,note)==expected
    note.write_bytes(b'hello\n')
    assert get(git,note)==b'ce013625030ba8dba906f756967f9e9ca394464a\n'
    note.write_bytes(b'h\ti\x01\n'+b'x'*79+b'\n')
    assert get(view,note)==b'nview | read only\nh   i?\n'+b'x'*79+b'\n[end]\n'
    print('PASS: Linux executables, terminal preview and 15 Git comparisons',flush=True)
    for pkg,files in [('lxutils',{'lprobe':probe,'nview':view,'hello.txt':d/'deb/usr/share/lxutils/hello.txt'}),
                      ('gitmini',{'hash-object':git})]:
        blob=(d/(pkg+'.npkg')).read_bytes()
        name,rev,manifest,deps,sizes,parts=npkg.unpack2(blob)
        assert (name,rev,deps)==(pkg,1,{}) and sizes=={k:v.stat().st_size for k,v in files.items()}
        for i,(leaf,path) in enumerate(sorted(files.items())):
            assert npkg.decompress(parts[f'{pkg}.{i}.blk'],sizes[leaf])==path.read_bytes()
        bad(npkg.unpack2,blob[:-1])
    bad(npkg_import.select,d/'lxutils.deb',['usr/bin/missing'])
    bad(npkg_import.deb,b'!<arch>\nshort')
    for name,typ in [('../escape',b'0'),('/absolute',b'0'),('usr/test',b'2'),('usr/test',b'1'),('usr/test',b'5'),('usr/test',b'0')]:
        path=d/'invalid.pkg.tar'
        with tarfile.open(path,'w') as tar:
            m=tarfile.TarInfo('.PKGINFO');m.size=1;tar.addfile(m,io.BytesIO(b'x'))
            f=tarfile.TarInfo(name);f.type=typ;tar.addfile(f)
            if typ==b'0':tar.addfile(tarfile.TarInfo('usr/test'))
        bad(npkg_import.select,path,['usr/test'])
    print('PASS: Debian and Arch extraction, exact package round trips and rejected malformed inputs',flush=True)
    run('bash','userspace/native/native.sh',d)
    run('gcc','-std=c11','-Os','-Wall','-Wextra','-Werror','-I.','-no-pie','-Wl,-z,noexecstack',
        'userspace/compat/model.c','kernel/process/elf.c','kernel/process/native.c',
        'kernel/process/user_task.c',d/'libnull.so.blob.o','-o',d/'model')
    run(d/'model',probe,git,view,d/'nread')

if __name__=='__main__':
    if not __debug__:sys.exit("Use normal Python, not -O")
    with tempfile.TemporaryDirectory(prefix='lx813-') as d:suite(Path(d))
''',
'userspace/compat/README.md':r'''# NullOS 8.10–8.13 | NullCompat preview

This is an add-on to NullOS 8.9, not a Linux kernel, chroot or VM.
Keep native programs on exec. Use lx only for known, reviewed Linux ABI
programs in locally verified packages. Signing proves which release you
accepted, not whether its code is safe. Do not run untrusted applications.

## Build and install

From the repository root in an x86-64 Linux Codespace (Python 3.9+, gcc,
GNU binutils, git, GNU tar, gzip, dpkg-deb, openssl and the 8.9 toolchain):

    python3 tools/nullos-813.py --check
    python3 tools/nullos-813.py
    bash tools/build-813.sh 7

Choose a fresh serial higher than your last signed catalog, replacing 7
everywhere. A new directory build-813-7 is required. Reuse the original
7.13 signing key; never publish it. This builds a separate 1 GiB image
for ISO creation; do not attach it in place of your working VDI. The
catalog contains hello, lxutils and gitmini by default. To keep older
packages in this catalog pass their .npkg paths (including dependencies)
after the serial. Existing installs keep their original receipts.

Back up the VM. Shut it down, change only the optical ISO. Put the new
ISO and NullRepo-7.py together on Windows, stop the old repository
service, and start the new one with py -3 .\\NullRepo-7.py. Keep the
existing 7.13 NAT and any separate Wi-Fi bridge settings. Boot from the ISO.

    ast version
    ast net test
    ast update
    ast install lxutils
    ast install gitmini
    ast verify lxutils
    ast verify gitmini
    lxinfo /apps/lxutils/lprobe
    lx /apps/lxutils/lprobe
    lx /apps/lxutils/nview --file /apps/lxutils/hello.txt
    lx /apps/gitmini/hash-object --file /apps/lxutils/hello.txt

Expected: 80x25, hello, and ce013625030ba8dba906f756967f9e9ca394464a,
all exit 0. The sample contains a trailing LF. Try the hash command with
the same filename but omit --file: it must fail to open (exit 3). Run
exec nread --file /apps/lxutils/hello.txt for the native regression.
Use ast upgrade NAME instead of install on later revisions. For source
rollback use the installer --undo with its printed backup name; this does
not roll back installed files, the VDI, or the highest accepted serial.

## 8.10 | Linux ABI

Linux x86-64 little-endian static PIE (ET_DYN), no interpreter, TLS,
shared libraries or relocations. Use the exact build flags in build.sh.
ELF compatibility checks are structural, not an instruction or syscall
audit. The stack has argc, argv, no environment and only AT_NULL.
Current x86-64 port uses the existing Ring 3 invalid-opcode trap for
SYSCALL when EFER.SCE is clear. Otherwise lx launch is unavailable.
This is slower than a hardware syscall entry path. Unknown calls return
-ENOSYS. Other invalid instructions remain faults. Native int 0x80
does not invoke native services from lx.

Supported subset: read, write, open, close, lseek, ioctl(TIOCGWINSZ),
sched_yield, getpid, exit, gettid, exit_group and openat(AT_FDCWD).
One explicit --file input snapshot of at most 1 MiB; must open its exact
argument spelling with O_RDONLY (optional O_CLOEXEC). No arbitrary paths,
stdin, terminal raw mode, networking, process creation or disk writes.
fd 3 only, 512-byte reads. Console writes limited to 256 bytes per call,
8192 total, sanitized as native output. The existing 300-tick budget
and 512 KiB executable limit apply. Root launch only.

## 8.11 | Selective host-side import

    python3 tools/npkg_import.py build-813-7/lxutils.deb build-813-7/probe.npkg \
        --name probe --revision 1 --member usr/bin/lprobe

Repeat --member for regular files; add --requires name:revision for
explicit NullOS dependencies. Debian ar data.tar and Arch .pkg.tar with
.PKGINFO are supported, plain or gz, xz, bz2, zst (install the matching
decompressor). Size limits: 64 MiB input, 128 MiB expanded tar, 16 files,
8 MiB combined. Selected files are flattened to unique leaf names. No
host extraction, links, hooks, postinstall scripts, upstream signature
validation or dependency conversion. Verify sources separately before
import or signing. Importing a binary does not make it runnable.

## 8.12 | Test boundary

    python3 tools/nullos-813.py --test
    python3 tools/test-813.py

The installer tests staged changes before writing. The standalone suite
runs only the included compiled Linux samples on Linux, checks the imported
payloads and compares Git IDs. It loads their actual ELFs in a C memory
model and replays their application logic via a register shim into the
real NullOS dispatcher. The model does not execute guest CPU instructions,
page tables, real interrupts or VirtualBox. Do the VM checks above too.

## 8.13 | Port groundwork

hash-object implements the unfiltered SHA-1 blob ID operation, not the Git
client. nview previews at most 20 rows with tabs and wrapping; it does not
save. nano remains the existing native NullEdit command. Neither sample
uses upstream project code. Full ports still need further OS interfaces.
''',
'userspace/compat/build.sh':r'''#!/usr/bin/env bash
set -euo pipefail
out=${1:?provide output directory}
mkdir -p "$out"
src=$(dirname "$0")
gcc -m64 -c "$src/start.S" -o "$out/start.o"
for app in lprobe nview hash-object; do
    gcc -std=c11 -Os -ffreestanding -fno-builtin -fPIE -m64 -mno-red-zone \
        -fno-stack-protector -fcf-protection=none -mgeneral-regs-only \
        -fno-asynchronous-unwind-tables -fno-unwind-tables -Wall -Wextra -Werror \
        -c "$src/$app.c" -o "$out/$app.o"
    ld -m elf_x86_64 -pie --no-dynamic-linker --hash-style=sysv -z noexecstack \
        -z separate-code -z max-page-size=4096 --build-id=none -e _start \
        -o "$out/$app" "$out/start.o" "$out/$app.o"
done
''',
'userspace/compat/hash-object.c':r'''/* Read-only Git SHA-1 blob ID. No filters, index or object database.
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
''',
'userspace/compat/linux.h':r'''#ifndef LX813_H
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
''',
'userspace/compat/lprobe.c':r'''#include "linux.h"
int main(int argc,char **argv)
{
    (void)argv;
    if(argc!=1 || call3(39,0,0,0)<=0 || call3(24,0,0,0)!=0) return 1;
    if(say("Linux ABI: getpid + yield + write OK\n")) return 2;
    uint16_t win[4]={0};
    long r=call3(16,1,0x5413,(long)win);
    if(r==-25) return say("stdout: not a terminal\n");
    if(r<0) return 3;
    char buf[24];
    say("Terminal: ");say(decimal(buf+24,win[1]));say("x");
    say(decimal(buf+24,win[0]));
    return say("\n");
}
''',
'userspace/compat/model.c':r'''#include <assert.h>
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
    assert(argc==5);
    struct user_backend ops={mk,drop,map,load,rd,activate,pc,tick};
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
''',
'userspace/compat/nview.c':r'''/* A first viewport for the editor port. ASCII, hard wrap, no writes. */
#include "linux.h"
int main(int argc,char **argv)
{
    if(argc!=2){say("nview: grant one file with --file PATH\n");return 2;}
    long fd=call3(257,-100,(long)argv[1],0);
    if(fd<0){say("nview: cannot open input\n");return 3;}
    uint16_t win[4]={0};
    long rc=call3(16,1,0x5413,(long)win);
    unsigned rows=20,cols=79;
    if(!rc && win[0]>5 && win[1]>1){
        if(win[0]<25) rows=win[0]-5;
        if(win[1]<80) cols=win[1]-1;
    }
    say("nview | read only\n");
    unsigned col=0;
    char line[80];
    long n=0;
    while(rows){
        uint8_t buf[512];
        n=call3(0,fd,(long)buf,sizeof buf);
        if(n<=0) break;
        for(long i=0;i<n && rows;i++){
            unsigned ch=buf[i];
            if(ch=='\r') continue;
            unsigned repeat=ch=='\t'?4-col%4:1;
            while(repeat-- && rows){
                if(ch!='\n' && col==cols){
                    line[col]=0;if(say(line) || say("\n")) return 4;
                    col=0;rows--;if(!rows) break;
                }
                if(ch!='\n') line[col++]=ch=='\t'?' ':(ch>=32 && ch<127?(char)ch:'?');
                if(ch=='\n'){
                    line[col]=0;if(say(line) || say("\n")) return 4;
                    col=0;rows--;
                }
            }
        }
    }
    if(col){line[col]=0;if(say(line) || say("\n")) return 4;}
    if(call3(3,fd,0,0)<0 || n<0) return 5;
    return say(rows?"[end]\n":"[preview limit]\n");
}
''',
'userspace/compat/packages.sh':r'''#!/usr/bin/env bash
set -euo pipefail
out=${1:?provide output directory}
rev=${2:-1}
bash userspace/compat/build.sh "$out"
root="$out/deb"
mkdir -p "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/lxutils"
cp "$out/lprobe" "$out/nview" "$root/usr/bin/"
printf 'hello\n' >"$root/usr/share/lxutils/hello.txt"
cat >"$root/DEBIAN/control" <<END
Package: lxutils
Version: 1.0-1
Architecture: amd64
Maintainer: NullOS <dev@example.invalid>
Description: Linux ABI probe for NullOS
END
chmod 0755 "$root/DEBIAN"
chmod 0644 "$root/DEBIAN/control"
dpkg-deb -Zgzip --root-owner-group --build "$root" "$out/lxutils.deb"
mkdir -p "$out/arch/usr/bin"
cp "$out/hash-object" "$out/arch/usr/bin/"
cat >"$out/arch/.PKGINFO" <<END
pkgname = gitmini
pkgbase = gitmini
pkgver = 1.0-1
pkgdesc = Read-only Git blob ID calculator
builddate = 1700000000
packager = NullOS
size = $(stat -c %s "$out/hash-object")
arch = x86_64
license = custom
END
tar -czf "$out/gitmini.pkg.tar.gz" -C "$out/arch" .PKGINFO usr/bin/hash-object
python3 tools/npkg_import.py "$out/lxutils.deb" "$out/lxutils.npkg" \
    --name lxutils --revision "$rev" --member usr/bin/lprobe --member usr/bin/nview --member usr/share/lxutils/hello.txt
python3 tools/npkg_import.py "$out/gitmini.pkg.tar.gz" "$out/gitmini.npkg" \
    --name gitmini --revision "$rev" --member usr/bin/hash-object
''',
'userspace/compat/start.S':r'''.text
.global _start
_start:
    xor %ebp,%ebp
    mov (%rsp),%rdi
    lea 8(%rsp),%rsi
    call main
    mov %eax,%edi
    mov $60,%eax
    syscall
    ud2
.section .note.GNU-stack,"",@progbits
''',
}
LOADTEST=r'''#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "kernel/process/native.h"
#include "kernel/arch/x86_64/user_mode.h"
extern const uint8_t _binary_nread_start[],_binary_nread_end[];
struct mapped {uint64_t base,n;unsigned flags;uint8_t *p;};
static struct mapped maps[80];
static unsigned nm,active,expectedImports;
static bool hasinput;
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
static void pc(char ch){(void)ch;}
static void tick(void){}
_Noreturn void kernel_panic(const char *msg){fprintf(stderr,"%s\n",msg);abort();}
bool user_mode_ready(void){return true;}
bool user_mode_build_frame(uintptr_t ip,uintptr_t sp,struct user_mode_frame *f){
    assert((sp&15)==0 && (lookup(ip,1)->flags&USER_X));
    *f=(struct user_mode_frame){ip,0x1b,0x202,sp,0x23};return true;
}
void user_session_enter(const struct user_frame *frame){
    assert(active);
    uint64_t *argv=ptr(frame->rsp,40);
    assert(argv[0]==(hasinput?2:1) && !argv[argv[0]+1]);
    assert(!strcmp(ptr(argv[1],6),"nread"));
    if(hasinput){
        assert(!strcmp(ptr(argv[2],5),"note"));
        assert(lookup(INPUT89,1)->flags==USER_R);
        assert(*(uint64_t *)ptr(INPUT89,8)==5);
        assert(!memcmp(ptr(INPUT89+264,5),"hello",5));
    }else assert(!lookup(INPUT89,1));
    unsigned linked=0;
    for(unsigned i=0;i<nm;i++) if(maps[i].base>=USER_BASE && maps[i].base<LIB89 && (maps[i].flags&USER_W)){
        for(unsigned j=0;j<maps[i].n;j+=8){
            uint64_t val;memcpy(&val,maps[i].p+j,8);
            if(val>=LIB89 && val<LIB89+ELF_IMAGE_MAX && lookup(val,1) && (lookup(val,1)->flags&USER_X)) ++linked;
        }
    }
    assert(linked==expectedImports);
    struct user_frame f=*frame;
    f.rax=5;assert(user_trap(&f,1) && f.rax==(hasinput?INPUT89:0));
    f.rax=4;f.rdi=17;assert(!user_trap(&f,1) && !active);
}
int main(int argc,char **argv){
    assert(argc==2);
    size_t n=(uintptr_t)_binary_nread_end-(uintptr_t)_binary_nread_start;
    struct info89 info;
    assert(native89(_binary_nread_start,n,0,0,&info) && info.dynamic && info.imports>=7);
    expectedImports=info.imports;
    struct user_backend ops={mk,drop,map,load,rd,activate,pc,tick};
    assert(user_tasks_init(&ops));
    struct args89 a={.count=2,.argv={"nread","note"},.file="note",.bytes="hello",.size=5};
    uint64_t id;struct user_task_info task;
    hasinput=true;
    assert(spawn89(_binary_nread_start,n,&a,&id) && user_tasks_run(20));
    assert(user_task_snapshot(&task,1)==1 && task.state==USER_EXITED && task.status==17);
    assert(user_task_reap(id) && !nm);
    hasinput=false;
    assert(user_task_spawn("nread",_binary_nread_start,n,&id) && user_tasks_run(20));
    assert(user_task_reap(id) && !nm);
    printf("PASS: native PIE, %u imports in libnull.so, task stack, input grant, exit and reap\n",expectedImports);
    FILE *fp=fopen(argv[1],"rb");assert(fp);
    uint8_t legacy[65536];size_t old=fread(legacy,1,sizeof legacy,fp);fclose(fp);
    assert(native89(legacy,old,0,0,&info) && !info.dynamic);
    for(unsigned i=0;i<64;i++) assert(!native89(_binary_nread_start,i,0,0,&info));
    uint8_t *tmp=malloc(n);assert(tmp);memcpy(tmp,_binary_nread_start,n);
    tmp[68]=7;assert(!native89(tmp,n,0,0,&info));memcpy(tmp,_binary_nread_start,n);
    for(size_t i=0;i+11<=n;i++) if(!memcmp(tmp+i,"libnull.so",11)) tmp[i]='X';
    assert(!native89(tmp,n,0,0,&info));free(tmp);
    puts("PASS: legacy hello, truncated headers, incorrect segment permissions and missing library");
    return 0;
}
'''
MODELTEST=r'''#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#define N89_MODEL 1
#define main nread_main
#define malloc m_malloc
#define realloc m_realloc
#define calloc m_calloc
#define free m_free
#define printf m_printf
#define strlen m_strlen
#define strcmp m_strcmp
#define memcmp m_memcmp
#define memmove m_memmove
#define memcpy m_memcpy
#define memset m_memset
#define open m_open
#define close m_close
#define read m_read
#define write m_write
#define getpid m_getpid
#define sched_yield m_yield
#define isatty m_isatty
#define _exit m_exit
#define putchar m_putchar
#define puts m_puts
#define lseek m_lseek
#include "libnull.c"
#include "nread.c"
#undef main
static struct {uint64_t size;char path[256];unsigned char buf[393217];} in;
static char output[1024];static size_t used;
long call89(long op,long a,long b){
    if(op==1){
        assert(b<=256 && used+(size_t)b<sizeof output);
        memcpy(output+used,(const void *)(uintptr_t)a,(size_t)b);
        used+=(size_t)b;return b;
    }
    if(op==2) return 41;
    if(op==5) return (long)&in;
    return -1;
}
extern int hostputs(const char *) __asm__("puts");
int main(void){
    char *args[]={"nread","/apps/pages/pages.dat",0};
    memcpy(in.path,args[1],strlen(args[1])+1);
    in.size=sizeof in.buf;
    for(size_t i=0;i<in.size-1;i++) in.buf[i]=i%65536<32768?(unsigned char)i:0;
    in.buf[in.size-1]=1;
    assert(nread_main(2,args)==0);
    hostputs(output);
    assert(strcmp(output,"nread  |  libnull.so  |  task 41\n/apps/pages/pages.dat\nBytes: 393217   LF: 768   NUL: 197376   FNV-1a: fac35b8c\n")==0);
    assert(open("other",O_RDONLY)==-1 && errno==ENOENT);
    int fd=open(in.path,O_RDONLY);
    unsigned char c=0;
    assert(fd==3 && lseek(fd,-1,SEEK_END)==393216 && read(fd,&c,1)==1 && c==1);
    assert(read(fd,&c,1)==0 && close(fd)==0 && read(fd,&c,1)<0 && errno==EBADF);
    char *p=calloc(64,1);assert(p && p[7]==0);p[0]='X';
    char *q=realloc(p,256);assert(q && q[0]=='X');free(q);
    assert(!calloc(SIZE_MAX,2) && errno==ENOMEM);
    p=malloc(64000);assert(p);free(p);
    hostputs("PASS: C runtime, seek/read/EOF, allocation, descriptor errors and generated pages.dat");
    return 0;
}
'''

if __name__=='__main__':
    try: main(sys.argv[1:])
    except (OSError,subprocess.CalledProcessError,subprocess.TimeoutExpired) as e:
        stop("8.13 installation stopped: "+str(e))

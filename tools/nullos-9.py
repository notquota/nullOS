#!/usr/bin/env python3
"""NullOS 9.1-9.8 preview, for an installed 8.13 tree.
Use python3 tools/nullos-9.py [--check | --test | --undo build-backup-9-...]
No firmware, VM images, user data, signing keys or live repository settings
are modified. The userspace/ch9 directory contains the SDK and README.
"""
import os, sys, shutil, tempfile, hashlib, json, subprocess
from pathlib import Path
def stop(msg): raise SystemExit(msg)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def run(root,*args):
    subprocess.run([str(x) for x in args],cwd=root,check=True,timeout=90)
def test(root):
    with tempfile.TemporaryDirectory(prefix="nullos9-lab-") as td:
        t=Path(td)
        for script in ['tools/build-9.sh','tools/release-9.sh','userspace/ch9/build.sh','userspace/compat/packages.sh','userspace/compat/build.sh']:
            run(root,'bash','-n',script)
        run(root,sys.executable,'-B','tools/test-813.py')
        run(root,sys.executable,'-B','tools/test-9.py')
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
    try:Path('userspace/ch9').rmdir()
    except OSError:pass
def main(argv):
    root=Path.cwd()
    if not (root/'kernel/process/compat813.inc').is_file() or not (root/'userspace/user.ld').is_file():
        stop("Run from your working NullOS 8.13 source directory.")
    files=list(map(Path,[*PATCH,*ADDED]))
    for p in files:
        if p.resolve()!=root/p or p.is_symlink():stop('Unexpected link: '+str(p))
    if argv==['--test']:
        if any(not p.is_file() for p in files):stop('9.8 sources missing. Use --check first.')
        return test(root)
    if len(argv)==2 and argv[0]=='--undo':
        b=Path(argv[1]).resolve()
        if b.parent!=root or not b.name.startswith("build-backup-9-"):stop('Use the exact backup folder.')
        old,new=json.loads((b/'manifest.json').read_text())
        for p in files:
            if sha(p)!=new[str(p)] or sha(b/p)!=old[str(p)]:stop("Edited since install or damaged backup: "+str(p))
        restore(b);print('8.13 sources restored, no VM files changed.');return
    if argv and argv!=['--check']:stop('Use --check, --test, --undo BACKUP or no options.')
    before={str(p):sha(p) for p in files}
    out=transform()
    if 'chmod 0755 "$root/DEBIAN"' not in Path('userspace/compat/packages.sh').read_text():
        stop('Use the corrected 8.13 installer first: DEBIAN mode fix is missing.')
    with tempfile.TemporaryDirectory(prefix="nullos9-stage-") as td:
        stage=Path(td)
        for name in ['kernel','userspace']:shutil.copytree(name,stage/name,symlinks=True)
        (stage/'tools').mkdir()
        for name in ['tools/npkg.py','tools/repo713.py','tools/npkg_import.py','tools/test-813.py']:
            shutil.copyfile(name,stage/name)
        for p,src in out.items():
            if (stage/p).resolve()!=stage/p:stop("Unexpected staged link.")
            (stage/p).parent.mkdir(parents=True,exist_ok=True)
            (stage/p).write_text(src)
        test(stage)
        if argv:print('Preflight passed. No changes.');return
        if any(before[str(p)]!=sha(p) for p in files):stop('Sources changed while testing. Retry.')
        b=Path(tempfile.mkdtemp(prefix="build-backup-9-",dir="."))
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
        print('Installed NullOS 9.8 preview. Read userspace/ch9/README.md.')
        print('Undo sources: python3 tools/nullos-9.py --undo',b.name)

PATCH={
'kernel/process/user_task.h':[
(r'''    void (*putc)(char);

    void (*timer_tick_eoi)(void);
};

typedef bool (*copyout813_fn)(void *,uint64_t,const void *,size_t);
void user_set_copyout813(copyout813_fn fn);

bool user_tasks_init(
    const struct user_backend *
''',r'''    void (*putc)(char);

    void (*timer_tick_eoi)(void);
};

typedef void *(*clone9_fn)(void *);
void user_set_clone9(clone9_fn);

typedef bool (*copyout813_fn)(void *,uint64_t,const void *,size_t);
void user_set_copyout813(copyout813_fn fn);

bool user_tasks_init(
    const struct user_backend *
'''),
],
'kernel/process/user_task.c':[
(r'''    SYS_YIELD = 3,
    SYS_EXIT = 4,
    SYS_INPUT = 5
};

struct task {
    struct user_task_info info;

    struct user_frame frame;

    void *space;
    bool input,compat813,opened;
    unsigned bytes,printed;
    uint64_t offset;
};

static struct task tasks[USER_TASK_MAX]
    DATA = {0};

static struct user_backend ops
    DATA = {0};
''',r'''    SYS_YIELD = 3,
    SYS_EXIT = 4,
    SYS_INPUT = 5
};

enum { FD9=12, PIPE9=4096 };
enum kind9 { NONE9,IN9,CON9,FILE9,PR9,PW9 };
struct desc9 { unsigned refs,kind,flags; uint64_t pos; };
struct group9 {
    struct desc9 desc[FD9*2];
    uint8_t pipe[PIPE9];
    unsigned head,count;

    struct io9 *out;
    int (*key)(void);
    void (*term)(char);
};
struct task {
    struct user_task_info info;

    struct user_frame frame;

    void *space;
    bool input,compat813;
    unsigned bytes,printed;
    uint64_t parent,child;
    struct group9 *group;
    struct desc9 *fd[FD9];
};

static struct group9 groups[USER_TASK_MAX] DATA={0};
static clone9_fn clone_cb DATA=0;
static void close9(struct task *t,unsigned i){
    if(t->fd[i]){t->fd[i]->refs--;t->fd[i]=0;}
}
static void release9(struct task *t);
static struct task tasks[USER_TASK_MAX]
    DATA = {0};

static struct user_backend ops
    DATA = {0};
'''),
(r'''
static unsigned ticks DATA = 0;
static unsigned remaining DATA = 0;

static bool ready DATA = false;

static copyout813_fn copyout813 DATA=0;
void user_set_copyout813(copyout813_fn fn)
{
    if(!ready) copyout813=fn;
''',r'''
static unsigned ticks DATA = 0;
static unsigned remaining DATA = 0;

static bool ready DATA = false;
void user_set_clone9(clone9_fn fn){if(!ready) clone_cb=fn;}

static copyout813_fn copyout813 DATA=0;
void user_set_copyout813(copyout813_fn fn)
{
    if(!ready) copyout813=fn;
'''),
(r'''
    t->space = space;
    t->input = args->file!=0;
    t->compat813=args->compat813;
    t->bytes=args->size;

    t->info.id = next_id++;

    size_t n = 0;

''',r'''
    t->space = space;
    t->input = args->file!=0;
    t->compat813=args->compat813;
    t->bytes=args->size;
    if(t->compat813){
        struct group9 *g=&groups[t-tasks];
        *g=(struct group9){.out=args->out,.key=args->getkey,.term=args->terminal};
        t->group=g;
        for(unsigned i=0;i<3;i++){
            g->desc[i]=(struct desc9){.refs=1,.kind=i?CON9:IN9};
            t->fd[i]=&g->desc[i];
        }
    }

    t->info.id = next_id++;

    size_t n = 0;

'''),
(r'''        t->info.state != USER_READY) {

        return false;
    }

    t->info.status = -1;
    t->info.state = USER_EXITED;

    return true;
}
''',r'''        t->info.state != USER_READY) {

        return false;
    }

    release9(t);
    t->info.status = -1;
    t->info.state = USER_EXITED;

    return true;
}
'''),
(r'''        t->info.state != USER_EXITED) {

        return false;
    }

    ops.destroy(t->space);

    *t = (struct task){0};

    return true;
}

static struct task *pick(void)
{
    for (size_t i = 1; i <= USER_TASK_MAX; i++) {
        size_t j = (cursor + i) % USER_TASK_MAX;

''',r'''        t->info.state != USER_EXITED) {

        return false;
    }

    release9(t);
    ops.destroy(t->space);

    *t = (struct task){0};

    return true;
}

/* The launcher owns one task family. An unreaped child must not retain
 * access to a grant or outlive a cancelled command. */
static void release9(struct task *t)
{
    if(!t->compat813) return;
    for(unsigned i=0;i<FD9;i++) close9(t,i);
    struct task *ch=t->child?find(t->child):0;
    if(ch && ch->parent==t->info.id && active!=ch){
        for(unsigned i=0;i<FD9;i++) close9(ch,i);
        ops.destroy(ch->space);
        *ch=(struct task){0};
    }
    t->child=0;
}
static struct task *pick(void)
{
    for (size_t i = 1; i <= USER_TASK_MAX; i++) {
        size_t j = (cursor + i) % USER_TASK_MAX;

'''),
(r'''    if (!exit) {
        active->frame = *frame;

        active->info.state = USER_READY;
    } else {
        active->info.state = USER_EXITED;
    }

    struct task *t = pick();

''',r'''    if (!exit) {
        active->frame = *frame;

        active->info.state = USER_READY;
    } else {
        release9(active);
        active->info.state = USER_EXITED;
    }

    struct task *t = pick();

'''),
(r'''         * Return control to the shell when
         * the session's time budget expires.
         */
        if (--remaining == 0) {
            active->frame = *frame;

            active->info.state = USER_READY;

            activate(0);

            return false;
        }

        if (++ticks < QUANTUM)
''',r'''         * Return control to the shell when
         * the session's time budget expires.
         */
        if (--remaining == 0) {
            active->frame = *frame;
            active->info.state = USER_READY;
            struct task *root=active->parent?find(active->parent):active;
            activate(0);
            if(root && root->child) release9(root);

            return false;
        }

        if (++ticks < QUANTUM)
'''),
],
'kernel/process/user_space.c':[
(r'''        size,
        false, false
    );
}

static bool live_write(void *s,uint64_t va,const void *data,size_t n)
{
    return transfer(s,va,(void *)data,n,true,true);
}

''',r'''        size,
        false, false
    );
}

/* Only the private PML4 slot is copied. No aliasing of writable pages. */
static bool duplicate9(uint64_t from,uint64_t to,unsigned level)
{
    uint64_t *a=table(from),*b=table(to);
    for(unsigned i=0;i<512;i++){
        if(!(a[i]&PAGE_PRESENT)) continue;
        uint64_t pa;
        if(!(a[i]&PAGE_USER) || (a[i]&PAGE_HUGE) || !allocate_page(&pa)) return false;
        b[i]=pa | (a[i] & (PAGE_PRESENT|PAGE_USER|PAGE_WRITE|PAGE_NX));
        if(level==1) copy(table(pa),table(a[i]),PAGE_SIZE);
        else if(!duplicate9(a[i],pa,level-1)) return false;
    }
    return true;
}
static void save_cpu_state(struct space *s);
static void *clone9(void *src)
{
    if(!current || current!=src) return 0;
    struct space *s=create_space();
    if(!s) return 0;
    uint64_t root=table(current->root)[USER_PML4_SLOT],pa;
    if(!(root&PAGE_USER) || !(root&PAGE_PRESENT) || !allocate_page(&pa)){
        destroy_space(s);return 0;
    }
    table(s->root)[USER_PML4_SLOT]=pa|PAGE_USER|PAGE_PRESENT|PAGE_WRITE;
    if(!duplicate9(root,pa,3)){destroy_space(s);return 0;}
    save_cpu_state(s);
    return s;
}

static bool live_write(void *s,uint64_t va,const void *data,size_t n)
{
    return transfer(s,va,(void *)data,n,true,true);
}

'''),
(r'''        : "r"(cr4)
        : "memory"
    );

    /* Do not enable opcode emulation if the CPU is using native SYSCALL. */
    if (!(efer & 1)) user_set_copyout813(live_write);
    *out = (struct user_backend){
        .create = create_space,
        .destroy = destroy_space,
        .map_zero = map_zero,
        .load = load,
''',r'''        : "r"(cr4)
        : "memory"
    );

    /* Do not enable opcode emulation if the CPU is using native SYSCALL. */
    if (!(efer & 1)){
        user_set_copyout813(live_write);
        user_set_clone9(clone9);
    }
    *out = (struct user_backend){
        .create = create_space,
        .destroy = destroy_space,
        .map_zero = map_zero,
        .load = load,
'''),
],
'kernel/process/native.h':[
(r'''#include "user_task.h"
#define INPUT89 (USER_BASE+UINT64_C(0x5000000))
#define LIB89 (USER_BASE+UINT64_C(0x2000000))
#define INPUT_MAX89 (1024u*1024u)
#define ARGS89 12
struct args89 {
    unsigned count;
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
''',r'''#include "user_task.h"
#define INPUT89 (USER_BASE+UINT64_C(0x5000000))
#define LIB89 (USER_BASE+UINT64_C(0x2000000))
#define INPUT_MAX89 (1024u*1024u)
#define ARGS89 12
#define OUT9 16384u
struct io9 {
    unsigned size;
    uint8_t data[OUT9];
    bool dirty;
};
struct args89 {
    unsigned count;
    const char *argv[ARGS89];
    const char *file;
    const void *bytes;
    unsigned size;
    bool compat813,tty;
    struct io9 *out;
    int (*getkey)(void);
    void (*terminal)(char);

};
struct info89 {
    uint64_t entry;
    unsigned imports;
    bool dynamic;
'''),
],
'kernel/process/compat813.inc':[
(r'''/* Linux x86-64 subset. No backing filesystem handles: fd 3 refers only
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
''',r'''/* NullCompat 9. No ambient FS access. Input, output and tty are explicit
 * launch capabilities. A single child shares open descriptions, not memory. */
static int gap9(void)
{
    for(unsigned i=0;i<FD9;i++) if(!active->fd[i]) return (int)i;
    return -24;
}
static int make9(unsigned kind,unsigned flags)
{
    int n=gap9();
    if(n<0) return n;
    for(unsigned i=0;i<FD9*2;i++){
        struct desc9 *d=active->group->desc+i;
        if(d->refs) continue;
        *d=(struct desc9){.refs=1,.kind=kind,.flags=flags};
        active->fd[n]=d;return n;
    }
    return -24;
}
static int match9(uint64_t path)
{
    if(!active->input) return -2;
    for(unsigned i=0;i<256;i++){
        char a,b;
        if(!ops.read(active->space,path+i,&a,1) ||
           !ops.read(active->space,INPUT89+8+i,&b,1)) return -14;
        if(a!=b) return -2;
        if(!a) return 0;
    }
    return -36;
}
static int lx_open(uint64_t path,uint64_t flags)
{
    struct io9 *out=active->group->out;
    if(flags&~UINT64_C(0x80643) || (flags&3)==3) return -22;
    if((flags&0x643) && !out) return -13;
    if((flags&512) && !(flags&3)) return -22;
    int rc=match9(path);if(rc) return rc;
    rc=make9(FILE9,flags);
    if(rc>=0 && (flags&512)){out->size=0;out->dirty=true;}
    return rc;
}
static bool refs9(unsigned kind)
{
    for(unsigned i=0;i<FD9*2;i++){
        struct desc9 *d=active->group->desc+i;
        if(d->refs && d->kind==kind) return true;
    }
    return false;
}
static int64_t rw9(struct desc9 *d,uint64_t addr,uint64_t n,bool write)
{
    uint8_t buf[512];
    struct group9 *g=active->group;
    if(!n) return 0;
    if(n>sizeof buf) n=sizeof buf;
    if(d->kind==IN9){
        if(write || !g->key) return -9;
        int k=g->key();if(k<0) return -11;
        buf[0]=k;return copyout813(active->space,addr,buf,1)?1:-14;
    }
    if(d->kind==CON9){
        if(!write) return -9;
        if(active->printed>=8192) return -27;
        if(n>WRITE_MAX) n=WRITE_MAX;
        if(n>8192-active->printed) n=8192-active->printed;
        int64_t r;
        if(!g->term) r=sys_write(addr,n);
        else{
            if(!ops.read(active->space,addr,buf,n)) return -14;
            for(unsigned i=0;i<n;i++) g->term(buf[i]);
            r=n;
        }
        if(r>0) active->printed+=r;
        return r;
    }
    if(d->kind==PW9 || d->kind==PR9){
        if(write!=(d->kind==PW9)) return -9;
        if(write){
            if(!refs9(PR9)) return -32;
            if(n>PIPE9-g->count) return -11;
            if(!ops.read(active->space,addr,buf,n)) return -14;
            for(unsigned i=0;i<n;i++) g->pipe[(g->head+g->count++)%PIPE9]=buf[i];
        }else{
            if(!g->count) return refs9(PW9)?-11:0;
            if(n>g->count) n=g->count;
            for(unsigned i=0;i<n;i++) buf[i]=g->pipe[(g->head+i)%PIPE9];
            if(!copyout813(active->space,addr,buf,n)) return -14;
            g->head=(g->head+n)%PIPE9;g->count-=n;
        }
        return n;
    }
    struct io9 *o=g->out;
    uint64_t len=o?o->size:active->bytes;
    if(write){
        if(!o || !(d->flags&3)) return -9;
        uint64_t pos=d->flags&1024?len:d->pos;
        if(pos>=OUT9) return -27;
        if(n>OUT9-pos) n=OUT9-pos;
        if(!ops.read(active->space,addr,buf,n)) return -14;
        while(o->size<pos) o->data[o->size++]=0;
        for(unsigned i=0;i<n;i++) o->data[pos+i]=buf[i];
        d->pos=pos+n;o->dirty=true;
        if(o->size<d->pos) o->size=d->pos;
    }else{
        if((d->flags&3)==1) return -9;
        if(d->pos>=len) return 0;
        if(n>len-d->pos) n=len-d->pos;
        if(!o && !ops.read(active->space,INPUT89+264+d->pos,buf,n)) return -14;
        if(!copyout813(active->space,addr,o?o->data+d->pos:buf,n)) return -14;
        d->pos+=n;
    }
    return n;
}
static int stat9(unsigned kind,uint64_t addr)
{
    uint64_t v[18]={0};
    bool reg=kind==FILE9;
    struct io9 *o=active->group->out;
    v[0]=1;v[1]=kind;v[2]=1;
    v[3]=reg?(o?0100600:0100400):(kind==PR9 || kind==PW9?0010600:0020600);
    v[6]=reg?(o?o->size:active->bytes):0;v[7]=4096;v[8]=(v[6]+511)/512;
    return copyout813(active->space,addr,v,sizeof v)?0:-14;
}
static int64_t fork9(struct user_frame *f)
{
    if(!clone_cb || active->parent || active->child || next_id>=INT32_MAX) return -11;
    for(unsigned i=0;i<USER_TASK_MAX;i++){
        struct task *ch=tasks+i;
        if(ch->info.state!=USER_UNUSED) continue;
        void *s=clone_cb(active->space);
        if(!s) return -12;
        *ch=*active;ch->space=s;
        ch->parent=active->info.id;active->child=ch->info.id=next_id++;
        ch->info.state=USER_READY;ch->frame=*f;ch->frame.rax=0;
        for(unsigned j=0;j<FD9;j++) if(ch->fd[j]) ch->fd[j]->refs++;
        return ch->info.id;
    }
    return -11;
}
static int64_t lx_call(struct user_frame *f)
{
    uint64_t nr=f->rax,a=f->rdi,b=f->rsi,c=f->rdx;
    struct desc9 *d=a<FD9?active->fd[a]:0;
    struct group9 *g=active->group;
    int r;
    switch(nr){
    case 0:case 1: return d?rw9(d,b,c,nr==1):-9;
    case 2:return lx_open(a,b);
    case 3:if(!d) return -9;close9(active,a);return 0;
    case 4:case 6:r=match9(a);return r?r:stat9(FILE9,b);
    case 5:return d?stat9(d->kind,b):-9;
    case 8:{
        if(!d) return -9;
        if(d->kind!=FILE9) return -29;
        if(c>2) return -22;
        int64_t base=c==0?0:c==1?d->pos:g->out?g->out->size:active->bytes;
        int64_t delta=(int64_t)b;
        if(delta < -base || delta>INT64_MAX-base) return -22;
        return d->pos=base+delta;
    }
    case 16:{
        if(!d) return -9;
        if((d->kind!=IN9 && d->kind!=CON9) || b!=0x5413) return -25;
        const uint16_t dims[4]={25,80,0,0};
        return copyout813(active->space,c,dims,8)?0:-14;
    }
    case 22:case 293:{
        if(nr==293 && (b&~UINT64_C(0x80800))) return -22;
        if(refs9(PR9) || refs9(PW9)) return -24;
        int ends[2];
        ends[0]=make9(PR9,0);if(ends[0]<0) return -24;
        ends[1]=make9(PW9,0);
        if(ends[1]<0){close9(active,ends[0]);return -24;}
        if(!copyout813(active->space,a,ends,sizeof ends)){
            close9(active,ends[0]);close9(active,ends[1]);return -14;
        }
        g->head=g->count=0;return 0;
    }
    case 32:case 33:
        if(!d) return -9;
        if(nr==32){r=gap9();if(r<0) return r;b=r;}
        if(b>=FD9) return -9;
        if(a!=b){close9(active,b);active->fd[b]=d;d->refs++;}
        return b;
    case 39:case 186:return active->info.id;
    case 57:return fork9(f);
    case 61:{
        struct task *ch=active->child?find(active->child):0;
        if(!ch || ((int32_t)a!=-1 && a!=active->child)) return -10;
        if(c>1 || f->r10) return -22;
        if(ch->info.state!=USER_EXITED) return c?0:-11;
        uint32_t status=ch->info.status<0?11:((unsigned)ch->info.status&255)<<8;
        if(b && !copyout813(active->space,b,&status,4)) return -14;
        int64_t id=ch->info.id;
        ops.destroy(ch->space);*ch=(struct task){0};active->child=0;return id;
    }
    case 110:return active->parent;
    case 257:return (int32_t)a==-100?lx_open(b,c):-9;
    case 262:
        if((int32_t)a!=-100 || f->r10) return -22;
        r=match9(b);return r?r:stat9(FILE9,c);
    default:return -38;
    }
}
static bool lx_resume(struct user_frame *f)
{
    f->rip+=2;f->rcx=f->rip;f->r11=f->rflags;
    if(f->rax==60 || f->rax==231){
        active->info.status=f->rdi&255;return switch_task(f,true);
    }
    if(f->rax==24){f->rax=0;return switch_task(f,false);}
    int64_t rc=lx_call(f);
    if(f->rax==61 && rc==-11){f->rip-=2;return switch_task(f,false);}
    f->rax=rc;return true;
}
'''),
],
'kernel/shell/help.c':[
(r'''    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update","Refresh the signed repository catalog."},
    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Processes","lxinfo","lxinfo APP","Check a packaged Linux static PIE."},
    {"Processes","lx","lx APP [--file PATH]","Run via NullCompat with optional read-only input."},
    {"Processes","elfinfo","elfinfo APP","Check static or native PIE imports without running."},
    {"Processes","exec","exec APP [ARGS]","Launch a native program, wait and reap."},
    {"Processes","exec","exec nread --file PATH","Grant one read-only file snapshot and count bytes."},
''',r'''    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update","Refresh the signed repository catalog."},
    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Processes","lx","lx APP --out /root/NEW","Save a new file after successful exit."},
    {"Processes","lx","lx APP --tty","Allow terminal input and ANSI colors for 30s."},
    {"Tools","git","git help","Git release history and local blob hashes."},
    {"Text","gnano","gnano /root/NAME","Share one text file with paired host GNU nano."},
    {"Processes","lxinfo","lxinfo APP","Check a packaged Linux static PIE."},
    {"Processes","lx","lx APP [--file PATH]","Run via NullCompat with optional read-only input."},
    {"Processes","elfinfo","elfinfo APP","Check static or native PIE imports without running."},
    {"Processes","exec","exec APP [ARGS]","Launch a native program, wait and reap."},
    {"Processes","exec","exec nread --file PATH","Grant one read-only file snapshot and count bytes."},
'''),
],
'kernel/shell/commands.c':[
(r'''
#include "access.inc"
#include "ast.inc"
#include "editor8.inc"
#include "native89.inc"

bool commands_execute(
    struct vga_console *console,
    char cwd[SHELL_PATH_CAPACITY],
    char *line,
''',r'''
#include "access.inc"
#include "ast.inc"
#include "editor8.inc"
#include "native89.inc"
#include "host9.inc"

bool commands_execute(
    struct vga_console *console,
    char cwd[SHELL_PATH_CAPACITY],
    char *line,
'''),
(r'''    if (equal(line,"logout") && !*argument) return false;
    if (session->must_change) {print_line(console,"Change administrator password first.");return true;}
    if(equal(line,"exec") || equal(line,"elfinfo") || equal(line,"lx") || equal(line,"lxinfo")){
        command89(console,cwd,session->uid,equal(line,"elfinfo") || equal(line,"lxinfo"),
                  equal(line,"lx") || equal(line,"lxinfo"),argument);
        return true;
    }
    if(equal(line,"nano") || equal(line,"nulledit")){
        editor8(console,cwd,session,cfg,argument);
        return true;
''',r'''    if (equal(line,"logout") && !*argument) return false;
    if (session->must_change) {print_line(console,"Change administrator password first.");return true;}
    if(equal(line,"exec") || equal(line,"elfinfo") || equal(line,"lx") || equal(line,"lxinfo")){
        command89(console,cwd,session->uid,equal(line,"elfinfo") || equal(line,"lxinfo"),
                  equal(line,"lx") || equal(line,"lxinfo"),argument);
        return true;
    }
    if(equal(line,"git") || equal(line,"gnano")){
        if(session->uid) print_line(console,"Root required.");
        else if(equal(line,"git")) git_cmd9(console,cwd,argument);
        else gnano9(console,cwd,session,cfg,argument,input);
        return true;
    }
    if(equal(line,"nano") || equal(line,"nulledit")){
        editor8(console,cwd,session,cfg,argument);
        return true;
'''),
],
'kernel/shell/native89.inc':[
(r'''    if(!nullfs_read_file(path,p,max>file.size?file.size:max,size) || *size!=file.size){
        kvfree(p);return 0;
    }
    return p;
}
static void wait89(struct vga_console *c,uint64_t id)
{
    struct user_task_info list[USER_TASK_MAX];
    bool ran=user_runtime_run(300);
    size_t n=user_task_snapshot(list,USER_TASK_MAX);
    for(size_t i=0;i<n;i++){
        if(list[i].id!=id) continue;
        if(list[i].state==USER_READY){
            (void)user_task_stop(id);
            print_line(c,ran?"exec: time budget reached.":"exec: runtime unavailable.");
        }else if(list[i].status<0){
            metric(c,"exec: exception vector ",(uint64_t)(-128-list[i].status));
        }else metric(c,"Exit status: ",(uint64_t)list[i].status);
        if(!user_task_reap(id)) print_line(c,"exec: use ps to check task state.");
        return;
    }
    print_line(c,"exec: task no longer present.");
}
static void command89(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args)
{
    if(uid){print_line(c,"Administrator required for native applications.");return;}
    unsigned len=length(args);
''',r'''    if(!nullfs_read_file(path,p,max>file.size?file.size:max,size) || *size!=file.size){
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
static void command89(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args)
{
    if(uid){print_line(c,"Administrator required for native applications.");return;}
    unsigned len=length(args);
'''),
(r'''    }
    struct args89 launch={.count=1,.argv={args},.compat813=compat};
    while(*tail){
        char *token=tail;tail=split(tail);
        if(launch.count==ARGS89){print_line(c,"exec: too many arguments.");goto done;}
        if(equal(token,"--file")){
            if(launch.count!=1 || !*tail || length(tail)>=256 ||
               !resolve_path(cwd,tail,selected) || private_file(selected) ||
               !(input=read89(selected,INPUT_MAX89,&launch.size))){
                print_line(c,"exec: select one readable, non-private file up to 1 MiB.");goto done;
''',r'''    }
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
'''),
(r'''        }
        launch.argv[launch.count++]=token;
    }
    uint64_t id;
    if(!spawn89(data,n,&launch,&id)){print_line(c,compat?"lx: mapping failed or SYSCALL emulation unavailable.":"exec: cannot map program or arguments.");goto done;}
    wait89(c,id);
done:
    if(image) kvfree(image);
    if(input) kvfree(input);
}
''',r'''        }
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
'''),
],
'kernel/shell/ast.inc':[
(r'''    if(equal(arg,"config")) {ast_config(c,s,cfg,rest);return;}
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
''',r'''    if(equal(arg,"config")) {ast_config(c,s,cfg,rest);return;}
    if(equal(arg,"drivers")) {ast_drivers(c,rest);return;}
    if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
    if(*rest) {ast_reference(c,arg);return;}
    if(equal(arg,"version") || equal(arg,"--version")) {
        print_line(c,"AST 1.6  |  NullOS 9.8  |  net 7.13  |  x86_64");
    } else if(equal(arg,"info")) {
        ast_heading(c,"NullOS x86_64");
        if(cfg) {vga_write(c,"Host: ");print_line(c,cfg->hostname);}
        vga_write(c,"User: ");print_line(c,s->name);
        metric(c,"UID:  ",s->uid);
'''),
],
}
ADDED={
'kernel/shell/io9.inc':r'''/* Opt-in terminal. Never forward arbitrary control sequences to the console. */
static struct {
    struct vga_console *console;
    unsigned state,param;
    uint8_t base;
} term9 __attribute__((section(".data")))={0};
static int get9(void)
{
    char key;
    if(!keyboard_pop(&key)) return -1;
    if(key==KEY_CANCEL) return 3;
    if(key==27 || key=='\n' || key=='\t' || key=='\b' || (key>=32 && key<=126)) return key;
    return -1;
}
static void put9(char ch)
{
    struct vga_console *c=term9.console;
    if(term9.state==1){term9.state=ch=='['?2:0;term9.param=0;return;}
    if(term9.state==2){
        if(ch>='0' && ch<='9' && term9.param<100){term9.param=term9.param*10+ch-'0';return;}
        unsigned p=term9.param;
        if(ch=='m'){
            const unsigned colors[]={0,4,2,6,1,5,3,7};
            if(!p || p==39) c->color=term9.base;
            if(p>=30 && p<=37) c->color=(c->color&240)|colors[p-30];
            if(p>=90 && p<=97) c->color=(c->color&240)|8|colors[p-90];
        }
        term9.state=0;return;
    }
    if(ch==27){term9.state=1;return;}
    vga_putc(c,ch=='\n'||ch=='\t'||(ch>=32&&ch<=126)?ch:'?');
}
static bool leaf9(const char *p)
{
    if(!ancestor("/root",p) || length(p)<=6 || p[6]=='.' || protected_file(p)) return false;
    for(unsigned i=6;p[i];i++){
        char k=p[i];
        if(i>=6+NULLFS_NAME_MAX || !(k=='_' || k=='-' || k=='.' ||
           (k>='a' && k<='z') || (k>='A' && k<='Z') || (k>='0' && k<='9'))) return false;
    }
    return true;
}
static struct io9 output9 __attribute__((section(".data")))={0};
static void commit9(struct vga_console *c,const char *p)
{
    if(!output9.dirty){print_line(c,"lx: no output requested by application.");return;}
    struct nullfs_entry e;
    if(!leaf9(p) || nullfs_lookup(p,&e) || !nullfs_create_entry(p,NULLFS_FILE,0)){
        print_line(c,"lx: cannot create new output.");return;
    }
    unsigned mode=0600,uid=0;
    uint32_t got;
    if(!nf_attr(p,&mode,&uid,true) || !nullfs_write_file(p,output9.data,output9.size) ||
       !nullfs_read_file(p,ed.snapshot,EMAX,&got) || got!=output9.size ||
       !crypto_equal(output9.data,(const uint8_t *)ed.snapshot,got)){
        print_line(c,"lx: save or verification failed; check new file.");
    }else{vga_write(c,"Saved: ");print_line(c,p);}
    crypto_wipe(ed.snapshot,sizeof ed.snapshot);
}
''',
'kernel/shell/host9.inc':r'''/* Restrict the relay to fixed verbs. Never evaluate input as a host command. */
static void git_cmd9(struct vga_console *c,char *cwd,char *arg)
{
    char *rest=split(arg);
    if(equal(arg,"hash-object") && *rest){
        const char *prefix="/apps/gitmini/hash-object --file ";
        char line[SHELL_LINE_CAPACITY+64];
        if(length(prefix)+length(rest)>=sizeof line){print_line(c,"Path too long.");return;}
        copy_string(line,prefix);copy_string(line+length(prefix),rest);
        command89(c,cwd,0,false,true,line);return;
    }
    const char *q=0;
    if(equal(arg,"rev-parse") && equal(rest,"HEAD")) q="G HEAD\n";
    if(!*rest){
        if(equal(arg,"log")) q="G LOG\n";
        if(equal(arg,"ls-files")) q="G FILES\n";
        if(equal(arg,"fetch")) q="G FETCH\n";
        if(equal(arg,"status")) q="G STATUS\n";
        if(equal(arg,"--version")) q="G VERSION\n";
    }
    if(!q){
        print_line(c,"Local: git hash-object PATH (install gitmini first)");
        print_line(c,"Host release: git status | log | fetch | rev-parse HEAD | ls-files");
        return;
    }
    unsigned n;
    if(!fetch713(c,q,1800,&n,false)) return;
    for(unsigned i=0;i<n;i++){
        unsigned char ch=bytes713[4+i];
        vga_putc(c,ch=='\n'||(ch>=32 && ch<=126)?ch:'?');
    }
    if(n && bytes713[3+n]!='\n') vga_putc(c,'\n');
}

static bool editor_rpc9(struct vga_console *c,const char *code,const char *action,unsigned *n)
{
    char line[480];
    if(length(action)>440) return false;
    copy_string(line,"N ");copy_string(line+2,code);
    line[18]=' ';copy_string(line+19,action);copy_string(line+length(line),"\n");
    bool ok=fetch713(c,line,8193,n,false);
    crypto_wipe(line,sizeof line);return ok;
}
static bool nano_ack9(struct vga_console *c,const char *code,const char *action)
{
    unsigned n;
    return editor_rpc9(c,code,action,&n) && n==2 && bytes713[4]=='O' && bytes713[5]=='K';
}
static void gnano9(struct vga_console *c,const char *cwd,const struct shell_session *s,
                   struct system_config *cfg,const char *arg,shell_input_fn input)
{
    char code[18]={0},line[404]={0};
    crypto_wipe(&ed,sizeof ed);
    if(!*arg || !resolve_path(cwd,arg,ed.path) || !leaf9(ed.path) ||
       !e_open(s,cfg) || ed.len>8192){
        print_line(c,"gnano: use a non-private /root/NAME, ASCII text up to 8 KiB.");goto end;
    }
    print_line(c,"Sends text to the local VM host. Do not send secrets.");
    vga_write(c,"One-time host code (blank cancels): ");
    if(!input || !input(c,code,sizeof code,true) || length(code)!=16) goto end;
    for(unsigned i=0;i<16;i++)
        if(!((code[i]>='0' && code[i]<='9') || (code[i]>='a' && code[i]<='f'))) goto end;
    if(!nano_ack9(c,code,"START")) goto end;
    const char *hex="0123456789abcdef";
    for(unsigned off=0;off<ed.len;){
        unsigned j=2;line[0]='D';line[1]=' ';
        while(j<402 && off<ed.len){
            unsigned v=(unsigned char)ed.buf[off++];
            line[j++]=hex[v>>4];line[j++]=hex[v&15];
        }
        line[j]=0;
        if(!nano_ack9(c,code,line)) goto end;
    }
    if(!nano_ack9(c,code,"EDIT")) goto end;
    print_line(c,"Approve on the host, save and exit GNU nano. Return here and press Enter.");
    for(;;){
        char key=editor_read_key();if(!key || key==27 || key==KEY_CANCEL) goto end;
        if(key!='\n') continue;
        unsigned n;
        if(!editor_rpc9(c,code,"READ",&n)) goto end;
        if(n==4 && bytes713[4]=='W'){print_line(c,"Host still editing. Press Enter after closing.");continue;}
        if(!n || bytes713[4]!='='){print_line(c,"Edit cancelled.");goto end;}
        for(unsigned i=1;i<n;i++){
            uint8_t k=bytes713[4+i];if(k!='\n' && k!='\t' && (k<32 || k>126)) goto end;
        }
        ed.pos=0;
        if(!e_change(ed.len,(const char *)bytes713+5,n-1)) goto end;
        ed.pos=0;ed.msg="Review edit. ^O save, ^X exit, ^Z undo.";
        vga_live(c);
        for(;;){
            e_draw(c);key=editor_read_key();
            if(!key || !e_key(key,s,cfg)) break;
        }
        vga_overlay(c,0,0,0);break;
    }
end:
    crypto_wipe(&ed,sizeof ed);crypto_wipe(code,sizeof code);
    crypto_wipe(line,sizeof line);crypto_wipe(bytes713,8197);
}
''',
'tools/test-9.py':r'''"""Offline smoke tests for NullOS 9: does not read the user's signing key."""
import contextlib,io,sys,os,tempfile,subprocess as sp,shutil,types,runpy,re,time
from pathlib import Path
from unittest.mock import patch
def run(*cmd,**kw):
    sp.run(cmd,check=True,timeout=60,**kw)
def rejected(fn,*args):
    try:fn(*args)
    except (KeyError,ValueError,OSError):return
    raise AssertionError('unexpected acceptance')
def suite(d):
    run('bash','userspace/ch9/build.sh',d)
    run('bash','userspace/native/native.sh',d)
    p=d/'posix9'
    run(p/'io9',d/'result')
    assert (d/'result').read_bytes().endswith(b'passed.\n')
    run(p/'pipe9')
    assert b'Key: Z' in sp.check_output([p/'tty9'],input=b'Z',timeout=4)
    run('gcc','-std=c11','-Wall','-Wextra','-Werror','-Os','-I.','-no-pie','-Wl,-z,noexecstack',
        'userspace/ch9/model.c','kernel/process/elf.c','kernel/process/native.c','kernel/process/user_task.c',
        d/'libnull.so.blob.o','-o',d/'model9')
    run(d/'model9',p/'io9',p/'pipe9',p/'tty9')
    # Isolated throwaway key and fixture. Do not trust a test image for boot.
    key=d/'.config/nullos/release713.pem';key.parent.mkdir(parents=True)
    run('openssl','genrsa','-out',key,'2048')
    m=sp.check_output(['openssl','rsa','-in',key,'-modulus','-noout']).decode().strip().split('=')[1].lower()
    for leaf in ['publish9.py','repo713.py','npkg.py','relay9.inc']:shutil.copyfile(Path('tools')/leaf,d/leaf)
    repo=d/'repo713.py'
    repo.write_text(re.sub('MODULUS=int\\("[0-9a-fA-F]+"','MODULUS=int("'+m+'"',repo.read_text()))
    iso=d/'test.iso';iso.write_bytes(bytes(32769)+b'CD001')
    with open(os.devnull,"wb") as sink:
        run(sys.executable,"-B",d/"publish9.py","8",iso,d/"posix9.npkg",env=dict(os.environ,HOME=str(d)),stdout=sink)
    h=runpy.run_path(str(d/'NullRepo-8.py'))
    base=h['Repo'](types.SimpleNamespace(local=None,origin=None,mirror=None))
    g=h['Git9'](str(d/'NullPackages.bundle'),base)
    assert g.serve(b'INDEX')==base.index and b'posix9.bin' in g.serve(b'G FILES')
    assert g.serve(b'G HEAD') in (g.head.encode(),) and b'packages 8' in g.serve(b'G LOG')
    assert b'git version' in g.serve(b'G VERSION')
    assert g.serve(b'GET posix9')==base.serve(b'GET posix9')
    assert g.serve(b'B posix9 1')==base.serve(b'B posix9 1')
    rejected(g.serve,b'G arbitrary')
    def broken(leaf,cap):
        raw=base.read(leaf,cap)
        return raw[:-1] if leaf.endswith('.blk') else raw
    rejected(h['checkpackages9'],broken,base.index)
    rejected(h['checkpackages9'],base.read,base.index[:-1]+bytes([base.index[-1]^1]))
    rejected(h['https'],'http://example.invalid/','index.bin',1288)
    g.source=str(d/"missing.bundle")
    with contextlib.redirect_stdout(io.StringIO()):g.background()
    assert 'failed' in g.state and g.serve(b'INDEX')==base.index
    g.tmp.cleanup()
    print('PASS: Git fetch, data blocks, rollback on failed fetch, damaged data/signature and plaintext rejection')
    with patch('shutil.which',return_value='/test/nano'),patch('subprocess.check_output',return_value=b'GNU nano'):
        with contextlib.redirect_stdout(io.StringIO()):editor=h["Nano9"](base)
    q=b'N '+editor.code+b' '
    rejected(editor.serve,b'N wrong START')
    assert editor.serve(q+b'START')==b'OK'
    assert editor.serve(q+b'D 4869')==b'OK'
    rejected(editor.serve,q+b'D 00')
    def fake(cmd,cwd,**kw):
        fn=Path(cwd)/'note.txt';assert fn.read_bytes()==b'Hi'
        fn.write_bytes(b'Hi!')
    with patch('builtins.input',return_value='YES'),patch('subprocess.run',side_effect=fake):
        assert editor.serve(q+b'EDIT')==b'OK'
        for _ in range(200):
            if editor.phase!='editing':break
            time.sleep(.01)
    assert editor.serve(q+b'READ')==b'=Hi!'
    rejected(editor.serve,q+b'READ')
    print('PASS: paired edit protocol with mock editor, single-use code, invalid text rejection')
if __name__=='__main__':
    if not __debug__:sys.exit('Use Python without -O.')
    with tempfile.TemporaryDirectory(prefix='ch9-') as d:suite(Path(d))
''',
'tools/publish9.py':'#!/usr/bin/env python3\n"""Package the *local trusted* build, then export a data-only Git bundle and HTTPS directory."""\nimport argparse,base64,sys,subprocess,tempfile,runpy\nfrom pathlib import Path\nimport npkg\n\ndef extend(src):\n    def swap(a,b):\n        nonlocal src\n        if src.count(a)!=1:raise ValueError(\'unexpected 7.13 relay source: \'+a)\n        src=src.replace(a,b)\n    swap(\'class Handler(\',Path(__file__).with_name(\'relay9.inc\').read_text()+\'\\nclass Handler(\')\n    swap(\'self.rfile.readline(64)\',\'self.rfile.readline(512)\')\n    swap(\'        group.add_argument("--origin")\',\'\'\'        group.add_argument("--origin")\n        if cmd=="serve":\n            group.add_argument("--git-bundle",type=Path)\n            group.add_argument("--git-url")\n            z.add_argument("--branch",default="main")\n            z.add_argument("--nano",action="store_true")\'\'\')\n    swap(\'    print("Catalog",repo.serial,"verified. Restart helper to refresh. Ctrl+C to stop.")\',\'\'\'    if a.git_bundle or a.git_url:\n        if a.git_bundle:\n            require(a.git_bundle.is_file() and not a.git_bundle.is_symlink(),"expected local .bundle")\n            src=str(a.git_bundle.resolve())\n        else:\n            src=a.git_url\n            require(re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]+)?/[A-Za-z0-9_./-]+",src),"use a trusted HTTPS Git URL without credentials")\n        repo=Git9(src,repo,a.branch)\n        print("Git release",repo.head,"signed catalog",repo.repo.serial)\n    else: print("Catalog",repo.serial,"verified. Restart for HTTPS refresh.")\n    if a.nano:repo=Nano9(repo)\'\'\')\n    compile(src,\'NullRepo\',\'exec\')\n    return src\n\ndef export(helper,out):\n    # Only invoked with the just-generated local Python helper, never downloaded code.\n    h=runpy.run_path(str(helper))\n    repo=h[\'Repo\'](argparse.Namespace(local=None,origin=None,mirror=None))\n    h[\'checkpackages9\'](repo.read,repo.index)\n    directory=out/\'https\'\n    directory.mkdir()\n    (directory/\'index.bin\').write_bytes(repo.index)\n    (directory/\'hello.bin\').write_bytes(h[\'HELLO\'])\n    for name,encoded in h[\'EXTRA8\'].items():\n        if Path(name).name!=name:raise ValueError(\'invalid package file\')\n        (directory/name).write_bytes(base64.b64decode(encoded,validate=True))\n    bundle=out/\'NullPackages.bundle\'\n    with tempfile.TemporaryDirectory() as work:\n        git=lambda *args:h[\'git9\'](work,*args)\n        git(\'init\',\'--quiet\',\'--template=\',\'-b\',\'main\')\n        for f in directory.iterdir():(Path(work)/f.name).write_bytes(f.read_bytes())\n        git(\'add\',\'--\',\'.\')\n        git(\'-c\',\'user.name=NullOS\',\'-c\',\'user.email=release@nullos.invalid\',\n            \'commit\',\'-q\',\'-m\',\'NullOS packages \'+str(repo.serial))\n        git(\'bundle\',\'create\',str(bundle.resolve()),\'refs/heads/main\')\n    print(\'Data-only Git bundle:\',bundle)\n    print(\'For HTTPS hosting, publish the contents of\',directory,\'(packages only).\')\n\ndef main(args):\n    serial=int(args[0]);iso=Path(args[1])\n    npkg.bundle(serial,iso,[Path(p) for p in args[2:]])\n    helper=iso.parent/(\'NullRepo-\'+str(serial)+\'.py\')\n    helper.write_text(extend(helper.read_text()))\n    export(helper,iso.parent)\nif __name__==\'__main__\':main(sys.argv[1:])\n',
'tools/relay9.inc':r'''# Chapter 9 extension, included verbatim in the signed-catalog helper.
import os, shutil, tempfile, threading, secrets, time

def git9(root,*args,cap=65536):
    # Private bare repository; no checkout, hooks, aliases or credentials.
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1',GIT_TERMINAL_PROMPT='0',
               GIT_NO_REPLACE_OBJECTS='1')
    cmd=['git','--no-pager','-c','core.hooksPath='+os.devnull,
         '-c','http.sslVerify=true','-c','http.followRedirects=false',
         '-c','protocol.allow=never','-c','protocol.https.allow=always',
         '-c','protocol.file.allow=always','-c','fetch.fsckObjects=true',*args]
    result=subprocess.run(cmd,cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,timeout=40)
    require(result.returncode==0 and len(result.stdout)<=cap,'git failed or response too large')
    return result.stdout

def checkpackages9(read,index):
    serial,rows=parse(index)
    for name,(_,size,digest) in rows.items():
        if name=='system':continue
        m=read(name+'.bin',size)
        require(len(m)==size and sha(m)==digest,'package digest mismatch')
        if not m.startswith(b'NPKG\0\0\0\2'):continue
        require(len(m)>=44,'bad manifest')
        count,deps=struct.unpack_from('>II',m,36)
        require(1<=count<=16 and deps<=8,'bad file count')
        pos=44+28*deps;block=0;total=0
        for i in range(count):
            require(pos+52<=len(m),'short manifest')
            left=int.from_bytes(m[pos+48:pos+52],'big');pos+=52;total+=left
            require(total<=8388608,'package exceeds limit')
            while left:
                n=min(32736,left);left-=n
                data=read(f'{name}.{block}.blk',32737);block+=1
                require(data and data[0] in (0,1),'bad block')
                if data[0]==0: raw=data[1:]
                else:
                    raw=bytearray();off=1
                    while off<len(data):
                        tag=data[off];off+=1
                        size=(tag&127)+1
                        if tag&128:
                            require(off<len(data),'bad run')
                            raw+=data[off:off+1]*size;off+=1
                        else:
                            require(off+size<=len(data),'bad literal')
                            raw+=data[off:off+size];off+=size
                        require(len(raw)<=n,'bad expansion')
                require(len(raw)==n and sha(raw)==m[pos:pos+32],'block mismatch')
                pos+=32
        require(pos==len(m),'extra manifest bytes')
    return serial,rows

class Git9:
    def __init__(self,source,base,branch='main'):
        self.repo=base;self.state='ready';self.source=source;self.lock=threading.Lock()
        self.tmp=tempfile.TemporaryDirectory(prefix='nullos9-')
        self.path=Path(self.tmp.name);self.head=None
        require(re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,62}',branch),'simple branch required')
        self.branch='refs/heads/'+branch
        git9(self.path,'init','--bare','--quiet','--template=')
        self.update()
    def git(self,*args,**kw):return git9(self.path,*args,**kw)
    def update(self):
        self.git('fetch','--no-tags','--no-recurse-submodules','--',self.source,self.branch)
        head=self.git('rev-parse','--verify','FETCH_HEAD^{commit}').strip().decode('ascii')
        require(re.fullmatch('[0-9a-f]{40}',head),'expected SHA1 Git repository')
        cache={}
        def take(leaf,cap):
            ref=head+':'+leaf
            size=int(self.git('cat-file','-s',ref))
            require(0<size<=cap,'invalid artifact size')
            data=self.git('cat-file','blob',ref,cap=cap)
            require(len(data)==size,'truncated blob')
            cache[leaf]=data;return data
        index=take('index.bin',1288)
        serial,rows=checkpackages9(take,index)
        with self.lock:
            old=self.repo
            require(serial>old.serial or (serial==old.serial and index==old.index),'older or conflicting release')
            if self.head and serial==old.serial:
                require(self.head==head,'new Git commit must increment serial')
            new=object.__new__(Repo)
            new.serial,new.rows,new.index,new.origin=serial,rows,index,None
            new.read=lambda leaf,cap:cache[leaf]
            self.repo=new;self.head=head;self.state='ready'
    def background(self):
        try:self.update()
        except Exception as e:
            print('Fetch failed:',str(e),flush=True)
            with self.lock:self.state='fetch failed; previous release retained'
    def serve(self,q):
        with self.lock:
            repo,head=self.repo,self.head
            if q==b'G FETCH':
                if self.state!='fetching':
                    self.state='fetching';threading.Thread(target=self.background,daemon=True).start()
                return b'Fetch started. Check git status before ast update.'
            if q==b'G STATUS':return f'{self.state} | signed catalog {repo.serial} | {head[:12]}'.encode()
        if q==b'G HEAD':return head.encode()
        if q==b'G LOG':return self.git('log','--no-show-signature','-8','--format=%h %s',head)[:1800]
        if q==b'G FILES':return self.git('ls-tree','-r','--name-only',head)[:1800]
        if q==b'G VERSION':return self.git('version')
        return repo.serve(q)

class Nano9:
    # One session only. No paths, arguments or commands from the VM.
    def __init__(self,repo):
        self.repo=repo;self.buf=bytearray();self.phase='new';self.code=secrets.token_hex(8).encode()
        self.deadline=time.monotonic()+600
        self.exe=shutil.which('nano')
        if not self.exe and os.name=='nt':
            p=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Git/usr/bin/nano.exe'
            if p.is_file():self.exe=str(p)
        require(self.exe and b'GNU nano' in subprocess.check_output([self.exe,'--version'],timeout=4),
                'GNU nano required on host PATH (or Git for Windows usr/bin)')
        print('One-time gnano code (10 min):',self.code.decode(),flush=True)
    def edit(self):
        try:
            if input('Edit one VM text copy in GNU nano? Type YES: ')!='YES':
                raise ValueError('not approved')
            with tempfile.TemporaryDirectory(prefix='nullos-edit-') as d:
                p=Path(d)/'note.txt';p.write_bytes(self.buf)
                subprocess.run([self.exe,'-I','-R','-L','note.txt'],cwd=d,check=True,timeout=480)
                require(not p.is_symlink() and p.is_file() and p.stat().st_size<=8192,'invalid edit')
                data=p.read_bytes()
                require(all(c in (9,10) or 32<=c<=126 for c in data),'ASCII/LF text only')
                self.buf=data;self.phase='done'
        except Exception as e:
            print('Edit cancelled:',e,flush=True);self.phase='abort'
    def serve(self,q):
        if not q.startswith(b'N '):return self.repo.serve(q)
        _,code,op=q.split(b' ',2)
        require(time.monotonic()<=self.deadline and secrets.compare_digest(code,self.code),'pairing failed')
        if op==b'START' and self.phase=='new':
            self.phase='upload';return b'OK'
        if op.startswith(b'D ') and self.phase=='upload':
            data=bytes.fromhex(op[2:].decode('ascii'))
            require(len(data)+len(self.buf)<=8192 and all(x in (9,10) or 32<=x<=126 for x in data),'invalid text')
            self.buf+=data;return b'OK'
        if op==b'EDIT' and self.phase=='upload':
            self.phase='editing';threading.Thread(target=self.edit,daemon=True).start();return b'OK'
        if op==b'READ':
            if self.phase=='editing':return b'WAIT'
            if self.phase=='abort':return b'CANCEL'
            if self.phase=='done':
                reply=b'='+self.buf;self.buf=b'';self.phase='closed';return reply
        raise ValueError('invalid editor request')
''',
'tools/build-9.sh':r'''#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
serial=${1:?usage: bash tools/build-9.sh NEW_SERIAL [extra.npkg ...]}
shift
if ! [[ $serial =~ ^[1-9][0-9]{0,9}$ ]] || ((serial<2 || serial>4294967295)); then
    echo "Invalid release serial" >&2; exit 1
fi
test -f "$HOME/.config/nullos/release713.pem" || {
    echo "Missing your existing 7.13 signing key. Do not replace it." >&2; exit 1; }
out=build-9-$serial
mkdir "$out"
bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
bash tools/build.sh "$out" 1024
bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-9.8.iso"
python3 tools/publish9.py "$serial" "$out/NullOS-9.8.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$@"
''',
'tools/release-9.sh':r'''#!/usr/bin/env bash
# Build new userspace packages against the unchanged Chapter 9 ISO.
# The currently running VM doesn't need to reattach the ISO.
set -euo pipefail
cd "$(dirname "$0")/.."
serial=${1:?usage: bash tools/release-9.sh NEW_SERIAL PREVIOUS_ISO [extra.npkg ...]}
image=${2:?give the exact 9.8 ISO that is already in use}
shift 2
[[ $serial =~ ^[1-9][0-9]{0,9}$ ]] && ((serial>=2 && serial<=4294967295)) || exit 1
test -f "$HOME/.config/nullos/release713.pem" || { echo "Original signing key required";exit 1; }
test -f "$image" || { echo "Missing ISO";exit 1; }
out=build-9-$serial
mkdir "$out"
cp -- "$image" "$out/NullOS-9.8.iso"
bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
python3 tools/publish9.py "$serial" "$out/NullOS-9.8.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$@"
echo "Move only the new NullPackages.bundle to the host. Keep your old helper running."
''',
'userspace/ch9/README.md':r'''# NullOS 9.1–9.8 | VirtualBox development build

## Setup

Start with the corrected, installed 8.13 sources in your x86-64 Linux
Codespace. Use the same compiler, OpenSSL, Git, Python, GNU tar and Debian
packaging tools. The installer tests a temporary tree before writing.
Builds require your original 7.13 signing key and matching public key.
Do not regenerate or distribute that key.

    python3 tools/nullos-9.py --check
    python3 tools/nullos-9.py
    bash tools/build-9.sh 8

Use a new number higher than every prior release. Substitute that number
in paths and commands. Extra .npkg paths may follow the number, including
all dependencies. The default catalog lists hello, lxutils, gitmini,
posix9 and a system ISO entry. It does not automatically republish old
packages. Treat the repository helper as trusted code: use only your own
locally built copy. Never run a helper downloaded from a package mirror.

Take a VM snapshot. Power down, keep the original NullFS VDI, mount the
new optical ISO once. Leave the existing 7.13 NAT localhost mapping in
place. Keep a separate COM1 bridge if you already use one. Stop the old
repository helper. Copy these files from build-9-8 to a common Windows
folder: NullOS-9.8.iso, NullRepo-8.py and NullPackages.bundle. In PowerShell:

    git --version
    py -3 .\NullRepo-8.py serve --git-bundle .\NullPackages.bundle

Add --nano if the host has GNU nano available on PATH or under Git for
Windows in usr/bin. No Git on the host? Run py -3 .\NullRepo-8.py for
the static signed package catalog instead. Git repository commands
require Git mode. The helper binds only to 127.0.0.1:4713.

## Inside NullOS (root)

    ast version
    ast net test
    git status
    git log
    git rev-parse HEAD
    git ls-files
    ast update
    ast install posix9
    ast verify posix9
    lx /apps/posix9/io9 --out /root/io9.txt
    cat /root/io9.txt
    lx /apps/posix9/pipe9
    lx /apps/posix9/tty9 --tty

Expect an exit status of zero, a verified new file, "fork + pipe + wait:
from child", and a green TTY prompt. Press one printable key within 30s.
Repeat the first lx command: --out must now refuse to overwrite the file.
For an already installed package use ast upgrade NAME, not ast install.
For the existing 8.13 local hash utility, install or retain gitmini, then:

    git hash-object /root/io9.txt

## Editor

    nano /root/notes.txt

This remains offline NullEdit, with Ctrl+O save and Ctrl+X exit, and works
without a helper. To use genuine GNU nano on the host, run the helper with
--nano added, then try:

    gnano /root/notes.txt

Type the host's one-time code in the guest. Only use non-sensitive ASCII
text (8 KiB or less). This explicitly shares the text with your host over
the existing unencrypted local NAT channel. Do not expose the relay to a
LAN or use it on an untrusted host. Names and paths are not transmitted.
Type YES in the host terminal. GNU nano opens a temporary, restricted
copy there. Save with Ctrl+S, exit Ctrl+X. Back in NullOS press Enter to
retrieve, review in NullEdit, then Ctrl+O to save to the VDI and Ctrl+X
to exit. Ctrl+Z undoes the imported edit before saving. One session per
helper startup; the code expires after 10 min, editor timeout 8 min. Esc
in the guest cancels retrieval, not an already running host editor.

## Updating packages without changing the ISO

For a userspace-only change (not kernel, drivers or boot code), in Codespaces:

    bash tools/release-9.sh 9 build-9-8/NullOS-9.8.iso

Supply prior extra packages and new packages as additional arguments.
This reuses the exact kernel ISO bytes and builds a new signed catalog and
Git bundle. For the local Git workflow, replace **only** the host's
NullPackages.bundle after the download is complete, leaving the existing
helper and VM running. Then:

    git fetch
    git status

Wait for "ready" and the new catalog number before continuing:

    ast update
    ast upgrade posix9
    ast verify posix9

If the old release remains, check the helper log. Fetch keeps the previous
verified in-memory copy on errors. Each generated bundle is a standalone
one-commit release, not the source repository's history. The chapter 9
updater does not automatically upgrade every package or run on login.
The old installer may replace package-owned files during an explicit
upgrade. It does not provide the Chapter 10 no-removals policy. Back up
important local data; never keep user documents inside /apps packages.

## Remote transport

For a real Git remote, commit the *contents* of build-9-8/https/ at the
root of a dedicated release branch. Include index.bin, all .bin and .blk
files even if ignored by your normal .gitignore. Do not use a source-only
branch. Do not publish keys, whole build trees, host scripts or the VDI.
Use a trusted, public, direct HTTPS Git endpoint, not a redirect:

    py -3 .\NullRepo-8.py serve --git-url https://example.org/releases.git --branch main

The host fetches a temporary bare repository without checkout. It verifies
the signed catalog and all package manifests and blocks before selecting a
commit. Git log and status describe this release repository, not a NullFS
working tree. Use a small trusted repo: Git may download its full history.
History text and commit IDs are informational, not signing authorities.

Alternatively, serve the contents of https/ as static files, then use:

    py -3 .\NullRepo-8.py serve --origin https://example.org/nullos/

Replace example URLs with real ones. Restart the helper for a changed
static HTTPS catalog. The 7.13 host TLS path checks certificates; the guest
verifies the signed metadata and data hashes. No TLS engine runs in the VM.
Artifacts exclude system.bin: this path publishes packages, not a boot
image. For kernel changes you still need a new build and reboot.

## Scope and tests

9.1: stat, fstat, lstat, limited newfstatat and open/openat on one named
snapshot. No arbitrary directory access. 9.2: 12 descriptors, dup/dup2,
seek and a new output grant (--out, direct /root/NAME, 16 KiB). Writes are
buffered until successful program exit. File creation and readback are not
a crash-atomic journal. 9.3: opt-in character input, VGA dimensions and
a subset of ANSI foreground color sequences. Not termios or curses.
9.4: small freestanding C API in c9.h, 32 KiB allocator, negative errno.
9.5: one child at a time, private page copies, shared descriptors, waitpid
via wait4, one 4 KiB nonblocking pipe, 512-byte reads/writes. No execve.
9.6–9.7: upstream GNU nano and Git run on the host, not native ports.
9.8: HTTPS publication and Git transport use the existing signed AST chain.
This is a development build for reviewed programs, not a sandbox for
arbitrary Linux executables. It is not a complete POSIX implementation.

    python3 tools/nullos-9.py --test
    python3 tools/nullos-9.py --undo build-backup-9-EXACTNAME

Undo only restores source files if unchanged. It cannot undo VDI changes,
an accepted serial, or a host release. The model tests exercise actual
kernel page table routines with mock physical memory and CPU transitions;
they do not boot your VM. Run the tests in VirtualBox as well.
''',
'userspace/ch9/build.sh':r'''#!/usr/bin/env bash
set -euo pipefail
out=${1:?output directory}
mkdir -p "$out"
src=userspace/ch9
gcc -m64 -c userspace/compat/start.S -o "$out/start9.o"
for unit in c9 io9 pipe9 tty9; do
    gcc -std=c11 -m64 -Os -ffreestanding -fno-builtin -fPIE -mgeneral-regs-only \
        -mno-red-zone -fno-stack-protector -fcf-protection=none -fno-asynchronous-unwind-tables \
        -fno-unwind-tables -Wall -Wextra -Werror -c "$src/$unit.c" -o "$out/$unit.o"
done
mkdir "$out/posix9"
for app in io9 pipe9 tty9; do
    ld -m elf_x86_64 -pie --no-dynamic-linker --hash-style=sysv -z noexecstack -z separate-code \
        -z max-page-size=4096 --build-id=none -e _start -o "$out/posix9/$app" \
        "$out/start9.o" "$out/c9.o" "$out/$app.o"
done
python3 tools/npkg.py build posix9 "${2:-1}" "$out/posix9" "$out/posix9.npkg"
''',
'userspace/ch9/c9.c':r'''#include "c9.h"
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
''',
'userspace/ch9/c9.h':r'''#ifndef NULLOS_C9
#define NULLOS_C9
#include <stddef.h>
#include <stdint.h>
#include "../compat/linux.h"
typedef long ssize_t;
size_t strlen(const char *);
void *memcpy(void *,const void *,size_t);
void *memset(void *,int,size_t);
int memcmp(const void *,const void *,size_t);
int strcmp(const char *,const char *);
void *malloc(size_t);
void *calloc(size_t,size_t);
void free(void *);
ssize_t write(int,const void *,size_t);
ssize_t read(int,void *,size_t);
long lseek(int,long,int);
int close(int);
int open(const char *,int);
int pipe(int *);
int fork(void);
int waitpid(int,int *,int);
int dup(int);
int puts(const char *);
int write_all(int,const void *,size_t);
#endif
''',
'userspace/ch9/io9.c':r'''#include "c9.h"
int main(int argc,char **argv){
    if(argc!=2){puts("Use --out /root/io9.txt");return 2;}
    int fd=open(argv[1],2|64|512);
    if(fd<0){puts("No write grant.");return 3;}
    int other=dup(fd);
    const char line[]="NullOS 9: read, write, seek, dup and fstat passed.\n";
    char *p=calloc(1,sizeof line);
    if(other<0 || !p || write_all(fd,line,sizeof line-1) || lseek(other,0,0)!=0) return 4;
    uint64_t stat[18];
    if(call3(5,fd,(long)stat,0) || stat[6]!=sizeof line-1 ||
       read(fd,p,sizeof line)!=sizeof line-1 || strcmp(p,line)) return 5;
    say(p);free(p);
    return close(fd) || close(other);
}
''',
'userspace/ch9/model.c':r'''/* Offline kernel tests. Use the real page tables but don't install CR3. */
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
''',
'userspace/ch9/pipe9.c':r'''#include "c9.h"
int main(void){
    int f[2],st=0;
    if(pipe(f)) return 2;
    volatile int local=1;
    int child=fork();
    if(child<0) return 3;
    if(!child){
        local=2;close(f[0]);
        if(write_all(f[1],"from child",10)) return 4;
        close(f[1]);return 17;
    }
    close(f[1]);
    if(waitpid(child,&st,0)!=child || st!=17*256 || local!=1) return 5;
    char text[11]={0};
    if(read(f[0],text,10)!=10 || strcmp(text,"from child") || read(f[0],text,1)!=0) return 6;
    close(f[0]);return puts("fork + pipe + wait: from child");
}
''',
'userspace/ch9/tty9.c':r'''#include "c9.h"
int main(void){
    say("\033[32mTTY ready\033[0m - press one printable key\n");
    for(;;){
        char ch;long n=read(0,&ch,1);
        if(n==-11){call3(24,0,0,0);continue;}
        if(n!=1) return 2;
        if(ch==3 || ch==27) return 0;
        if(ch<32 || ch>126) continue;
        say("Key: ");write(1,&ch,1);return say("\n");
    }
}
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
        stop("9.8 installation stopped: "+str(e))

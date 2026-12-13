#!/usr/bin/env python3
"""NullOS 8.6-8.9 preview, for an installed 8.5 tree.
Use python3 tools/nullos-89.py [--check | --test | --undo build-backup-89-...]
No firmware, VM images, user data, signing keys or live repository settings
are modified. The userspace/native directory contains the SDK and README.
"""
import os, sys, shutil, tempfile, hashlib, json, subprocess
from pathlib import Path
def stop(msg): raise SystemExit(msg)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def run(root,*args):
    subprocess.run([str(x) for x in args],cwd=root,check=True,timeout=90)
def test(root):
    with tempfile.TemporaryDirectory(prefix="nullos89-lab-") as td:
        t=Path(td)
        run(root,'bash','-n','tools/build.sh')
        run(root,'bash','userspace/native/native.sh',t)
        run(root,'gcc','-m64','-c','userspace/hello.S','-o',t/'legacy.o')
        run(root,'ld','-m','elf_x86_64','-T','userspace/user.ld',t/'legacy.o','-o',t/'legacy')
        opts=['gcc','-m64','-std=c11','-Wall','-Wextra','-Werror','-Os']
        for src in ['kernel/process/elf.c','kernel/process/user_task.c','kernel/process/native.c',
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
    try:Path('userspace/native').rmdir()
    except OSError:pass
def main(argv):
    root=Path.cwd()
    if not (root/'kernel/shell/lifecycle.inc').is_file() or not (root/'userspace/user.ld').is_file():
        stop("Run from your working NullOS 8.5 source directory.")
    files=list(map(Path,[*PATCH,*ADDED]))
    for p in files:
        if p.resolve()!=root/p or p.is_symlink():stop('Unexpected link: '+str(p))
    if argv==['--test']:
        if any(not p.is_file() for p in files):stop('8.9 sources missing. Use --check first.')
        return test(root)
    if len(argv)==2 and argv[0]=='--undo':
        b=Path(argv[1]).resolve()
        if b.parent!=root or not b.name.startswith("build-backup-89-"):stop('Use the exact backup folder.')
        old,new=json.loads((b/'manifest.json').read_text())
        for p in files:
            if sha(p)!=new[str(p)] or sha(b/p)!=old[str(p)]:stop("Edited since install or damaged backup: "+str(p))
        restore(b);print('8.5 sources restored, no VM files changed.');return
    if argv and argv!=['--check']:stop('Use --check, --test, --undo BACKUP or no options.')
    before={str(p):sha(p) for p in files}
    out=transform()
    with tempfile.TemporaryDirectory(prefix="nullos89-stage-") as td:
        stage=Path(td)
        for name in ['kernel','userspace']:shutil.copytree(name,stage/name,symlinks=True)
        for p,src in out.items():
            if (stage/p).resolve()!=stage/p:stop("Unexpected staged link.")
            (stage/p).parent.mkdir(parents=True,exist_ok=True)
            (stage/p).write_text(src)
        test(stage)
        if argv:print('Preflight passed. No changes.');return
        if any(before[str(p)]!=sha(p) for p in files):stop('Sources changed while testing. Retry.')
        b=Path(tempfile.mkdtemp(prefix="build-backup-89-",dir="."))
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
        print('Installed NullOS 8.9 preview. Read userspace/native/README.md.')
        print('Undo sources: python3 tools/nullos-89.py --undo',b.name)

PATCH={
'kernel/process/elf.c':[
(r'''{
    return offset <= size &&
           count <= size - offset;
}

bool elf_parse(
    const void *image,
    size_t size,
    struct elf_plan *out
)
{
    const unsigned char *p = image;

    if (!p || !out ||
''',r'''{
    return offset <= size &&
           count <= size - offset;
}

static bool parse89(
    const void *image,
    size_t size,
    struct elf_plan *out,uint64_t bias,bool library
)
{
    const unsigned char *p = image;

    if (!p || !out ||
'''),
(r'''        p[2] != 'L' ||
        p[3] != 'F' ||
        p[4] != 2 ||
        p[5] != 1 ||
        p[6] != 1 ||
        le(p + 16, 2) != 2 ||
        le(p + 18, 2) != 62 ||
        le(p + 20, 4) != 1 ||
        le(p + 52, 2) != 64 ||
        le(p + 54, 2) != 56) {

''',r'''        p[2] != 'L' ||
        p[3] != 'F' ||
        p[4] != 2 ||
        p[5] != 1 ||
        p[6] != 1 ||
        le(p + 16, 2) != (bias?3u:2u) ||
        le(p + 18, 2) != 62 ||
        le(p + 20, 4) != 1 ||
        le(p + 52, 2) != 64 ||
        le(p + 54, 2) != 56) {

'''),
(r'''        !range(phoff, (uint64_t)phnum * 56, size)) {
        return false;
    }

    out->count = 0;
    out->entry = entry;

    bool entry_ok = false;

    uint64_t total = 0;

    for (unsigned i = 0; i < phnum; i++) {
        const unsigned char *h =
            p + phoff + i * 56;

        uint64_t type = le(h, 4);

        /*
         * Dynamic libraries, interpreters and
         * TLS are not supported yet.
         */
        if (type == 2 || type == 3 || type == 7)
            return false;

        if (type != 1)
            continue;

''',r'''        !range(phoff, (uint64_t)phnum * 56, size)) {
        return false;
    }

    out->count = 0;
    if(bias){
        if(entry>=ELF_IMAGE_MAX || (library && entry)) return false;
        entry+=bias;
    }
    out->entry = entry;

    bool entry_ok = library;

    uint64_t total = 0;

    for (unsigned i = 0; i < phnum; i++) {
        const unsigned char *h =
            p + phoff + i * 56;

        uint64_t type = le(h, 4);

        /* Only native PIE may carry a dynamic table. */
        if ((!bias && type==2) || type==3 || type==7 ||
            (type==0x6474e551u && (le(h+4,4)&1)))
            return false;

        if (type != 1)
            continue;

'''),
(r'''
        /*
         * Validate sizes, permissions,
         * alignment and address boundaries.
         */
        if (flags & ~UINT64_C(7) ||
            !(flags & 4) ||
            ((flags & 3) == 3) ||
            filesz > memsz ||
            !range(off, filesz, size) ||
''',r'''
        /*
         * Validate sizes, permissions,
         * alignment and address boundaries.
         */
        if(bias){
            if(va>=ELF_IMAGE_MAX || memsz>ELF_IMAGE_MAX-va ||
               (align>1 && (bias&(align-1))) || ((va^off)&4095)) return false;
            va+=bias;
        }
        if (flags & ~UINT64_C(7) ||
            !(flags & 4) ||
            ((flags & 3) == 3) ||
            filesz > memsz ||
            !range(off, filesz, size) ||
'''),
(r'''            entry_ok = true;
        }
    }

    return out->count && entry_ok;
}''',r'''            entry_ok = true;
        }
    }

    return out->count && entry_ok;
}

bool elf_parse(const void *data,size_t n,struct elf_plan *out)
{
    return parse89(data,n,out,0,false);
}
bool elf_parse_pie(const void *data,size_t n,struct elf_plan *out,uint64_t bias,bool library)
{
    if(bias<USER_BASE || bias>USER_IMAGE_END-ELF_IMAGE_MAX) return false;
    return parse89(data,n,out,bias,library);
}
'''),
],
'kernel/process/elf.h':[
(r'''    const void *image,
    size_t size,
    struct elf_plan *out
);

#endif''',r'''    const void *image,
    size_t size,
    struct elf_plan *out
);

bool elf_parse_pie(const void *,size_t,struct elf_plan *,uint64_t,bool);
#endif'''),
],
'kernel/process/user_task.c':[
(r'''#include "user_task.h"

#include "../arch/x86_64/user_mode.h"
#include "../arch/x86_64/exceptions.h"

#define DATA __attribute__((section(".data")))
''',r'''#include "native.h"

#include "../arch/x86_64/user_mode.h"
#include "../arch/x86_64/exceptions.h"

#define DATA __attribute__((section(".data")))
'''),
(r'''
enum {
    SYS_WRITE = 1,
    SYS_GETTID = 2,
    SYS_YIELD = 3,
    SYS_EXIT = 4
};

struct task {
    struct user_task_info info;

    struct user_frame frame;

    void *space;
};

static struct task tasks[USER_TASK_MAX]
    DATA = {0};

static struct user_backend ops
    DATA = {0};

static struct elf_plan plan
    DATA = {0};

static struct task *active
    DATA = 0;

static uint64_t next_id DATA = 1;
''',r'''
enum {
    SYS_WRITE = 1,
    SYS_GETTID = 2,
    SYS_YIELD = 3,
    SYS_EXIT = 4,
    SYS_INPUT = 5
};

struct task {
    struct user_task_info info;

    struct user_frame frame;

    void *space;
    bool input;
};

static struct task tasks[USER_TASK_MAX]
    DATA = {0};

static struct user_backend ops
    DATA = {0};



static struct task *active
    DATA = 0;

static uint64_t next_id DATA = 1;
'''),
(r'''    }

    return 0;
}

bool user_task_spawn(
    const char *name,
    const void *image,
    size_t size,
    uint64_t *id
)
{
    if (!ready ||
        active ||
        !name ||
        !*name ||
        !id ||
        next_id == UINT64_MAX ||
        !elf_parse(image, size, &plan)) {

        return false;
    }

    struct task *t = 0;

    for (size_t i = 0; i < USER_TASK_MAX; i++) {
        if (tasks[i].info.state == USER_UNUSED) {
''',r'''    }

    return 0;
}

bool user_task_spawn(const char *name,const void *image,size_t size,uint64_t *id)
{
    const struct args89 a={.count=1,.argv={name}};
    return spawn89(image,size,&a,id);
}

bool spawn89(const void *image,size_t size,const struct args89 *args,uint64_t *id)
{
    if(!ready || active || !args || !args->count || !args->argv[0] || !*args->argv[0] ||
       !image || !id || next_id==UINT64_MAX) return false;
    const char *name=args->argv[0];

    struct task *t = 0;

    for (size_t i = 0; i < USER_TASK_MAX; i++) {
        if (tasks[i].info.state == USER_UNUSED) {
'''),
(r'''    void *space = ops.create();

    if (!space)
        return false;

    /*
     * Map executable segments.
     */
    for (size_t i = 0; i < plan.count; i++) {
        const struct elf_segment *s =
            &plan.segments[i];

        if (!ops.map_zero(
                space,
                s->page_base,
                s->page_size,
                s->permissions
            ) ||
            (s->file_size && !ops.load(
                space,
                s->address,
                (const unsigned char *)image + s->offset,
                s->file_size
            ))) {

            goto fail;
        }
    }

    /*
     * Allocate userspace stack.
     */
    if (!ops.map_zero(
            space,
            USER_STACK_BASE,
            USER_STACK_SIZE,
            USER_R | USER_W
        )) {

        goto fail;
    }

    struct user_mode_frame entry;

    if (!user_mode_build_frame(
            plan.entry,
            USER_TOP,
            &entry
        )) {

        goto fail;
    }
''',r'''    void *space = ops.create();

    if (!space)
        return false;

    struct info89 info;
    uint64_t stack;
    if(!native89(image,size,&ops,space,&info) || !stack89(args,&ops,space,&stack)) goto fail;

    struct user_mode_frame entry;

    if (!user_mode_build_frame(
            info.entry,
            stack,
            &entry
        )) {

        goto fail;
    }
'''),
(r'''    t->frame.rflags = entry.rflags;
    t->frame.rsp = entry.rsp;
    t->frame.ss = entry.ss;

    t->space = space;

    t->info.id = next_id++;

    size_t n = 0;

''',r'''    t->frame.rflags = entry.rflags;
    t->frame.rsp = entry.rsp;
    t->frame.ss = entry.ss;

    t->space = space;
    t->input = args->file!=0;

    t->info.id = next_id++;

    size_t n = 0;

'''),
(r'''                frame->rsi
            );

            break;

        case SYS_GETTID:

            frame->rax = active->info.id;

            break;
''',r'''                frame->rsi
            );

            break;

        case SYS_INPUT:
            frame->rax=active->input?INPUT89:0;
            break;

        case SYS_GETTID:

            frame->rax = active->info.id;

            break;
'''),
],
'kernel/shell/commands.c':[
(r'''}

#include "access.inc"
#include "ast.inc"
#include "editor8.inc"

bool commands_execute(
    struct vga_console *console,
    char cwd[SHELL_PATH_CAPACITY],
    char *line,
''',r'''}

#include "access.inc"
#include "ast.inc"
#include "editor8.inc"
#include "native89.inc"

bool commands_execute(
    struct vga_console *console,
    char cwd[SHELL_PATH_CAPACITY],
    char *line,
'''),
(r'''        return true;

    char *argument = split(line);
    if (equal(line,"logout") && !*argument) return false;
    if (session->must_change) {print_line(console,"Change administrator password first.");return true;}
    if(equal(line,"nano") || equal(line,"nulledit")){
        editor8(console,cwd,session,cfg,argument);
        return true;
    }
    if(ip_cmd(console,line,argument)) return true;
''',r'''        return true;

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
    }
    if(ip_cmd(console,line,argument)) return true;
'''),
],
'kernel/shell/ast.inc':[
(r'''    if(equal(arg,"config")) {ast_config(c,s,cfg,rest);return;}
    if(equal(arg,"drivers")) {ast_drivers(c,rest);return;}
    if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
    if(*rest) {ast_reference(c,arg);return;}
    if(equal(arg,"version") || equal(arg,"--version")) {
        print_line(c,"AST 1.3  |  NullOS 8.5  |  net 7.13  |  x86_64");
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
        print_line(c,"AST 1.4  |  NullOS 8.9  |  net 7.13  |  x86_64");
    } else if(equal(arg,"info")) {
        ast_heading(c,"NullOS x86_64");
        if(cfg) {vga_write(c,"Host: ");print_line(c,cfg->hostname);}
        vga_write(c,"User: ");print_line(c,s->name);
        metric(c,"UID:  ",s->uid);
'''),
],
'kernel/shell/help.c':[
(r'''    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update","Refresh the signed repository catalog."},
    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Text","nano","nano FILE","NullEdit: ^O save, ^X exit, ^W find. Root: /etc/nullos.conf"},
    {"Files","ls","ls [-la] [PATH]","List entries; -a includes dotfiles, -l shows modes."},
    {"Files","tree","tree [PATH]","Show nested directories and files."},
    {"Files","find","find PATH [NAME]","Print paths matching an exact name."},
    {"Files","du","du [PATH]","Sum visible logical file sizes in bytes."},
''',r'''    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update","Refresh the signed repository catalog."},
    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Processes","elfinfo","elfinfo APP","Check static or native PIE imports without running."},
    {"Processes","exec","exec APP [ARGS]","Launch a native program, wait and reap."},
    {"Processes","exec","exec nread --file PATH","Grant one read-only file snapshot and count bytes."},
    {"Text","nano","nano FILE","NullEdit: ^O save, ^X exit, ^W find. Root: /etc/nullos.conf"},
    {"Files","ls","ls [-la] [PATH]","List entries; -a includes dotfiles, -l shows modes."},
    {"Files","tree","tree [PATH]","Show nested directories and files."},
    {"Files","find","find PATH [NAME]","Print paths matching an exact name."},
    {"Files","du","du [PATH]","Sum visible logical file sizes in bytes."},
'''),
],
'tools/build.sh':[
(r'''        hello.elf \
        hello_blob.o
)


objects=("$work/hello_blob.o")


# Compile all kernel C and assembly sources.

while IFS= read -r -d '' src; do
''',r'''        hello.elf \
        hello_blob.o
)


echo "[ BUILD ] Native PIE + libnull.so"
bash userspace/native/native.sh "$work"
objects=("$work/hello_blob.o" "$work/nread.blob.o" "$work/libnull.so.blob.o")


# Compile all kernel C and assembly sources.

while IFS= read -r -d '' src; do
'''),
(r'''
mv \
    "$work/kernel.elf" \
    "$work/kernel.bin" \
    "$work/hello.elf" \
    "$out/"

mv -n \
    "$work/boot/nullos.img" \
    "$out/boot/nullos.img"
''',r'''
mv \
    "$work/kernel.elf" \
    "$work/kernel.bin" \
    "$work/hello.elf" \
    "$work/nread" "$work/libnull.so" \
    "$out/"

mv -n \
    "$work/boot/nullos.img" \
    "$out/boot/nullos.img"
'''),
],
}
ADDED={
'kernel/process/native.h':r'''#ifndef NATIVE89_H
#define NATIVE89_H
#include "user_task.h"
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
''',
'kernel/process/native.c':r'''#include "native.h"

extern const uint8_t _binary_libnull_so_start[],_binary_libnull_so_end[];
typedef struct {
    const uint8_t *data,*strings,*symbols;
    struct elf_plan plan;
    uint64_t tags[32],bias;
    unsigned count;
} Obj89;
static Obj89 app89 __attribute__((section(".data")))={0};
static Obj89 lib89 __attribute__((section(".data")))={0};

static uint64_t le89(const uint8_t *p,unsigned n)
{
    uint64_t v=0;
    for(unsigned i=0;i<n;i++) v|=(uint64_t)p[i]<<(8*i);
    return v;
}
static bool match89(const char *s,const char *t)
{
    if(!s || !t) return false;
    while(*s && *s==*t){s++;t++;}
    return *s==*t;
}
/* An offset has to fit within one segment. Tables are always file-backed. */
static const struct elf_segment *region89(const Obj89 *o,uint64_t offset,uint64_t size,
                                          unsigned flags,bool file)
{
    if(offset>=ELF_IMAGE_MAX || !size) return 0;
    uint64_t va=o->bias+offset;
    for(unsigned i=0;i<o->plan.count;i++){
        const struct elf_segment *s=&o->plan.segments[i];
        uint64_t n=file?s->file_size:s->memory_size;
        if((s->permissions&flags)==flags && va>=s->address &&
           va-s->address<n && size<=n-(va-s->address)) return s;
    }
    return 0;
}
static const uint8_t *view89(const Obj89 *o,uint64_t offset,uint64_t n)
{
    const struct elf_segment *s=region89(o,offset,n,USER_R,true);
    if(!s) return 0;
    return o->data+s->offset+((o->bias+offset)-s->address);
}
static const char *string89(const Obj89 *o,uint64_t at)
{
    if(at>=o->tags[10] || !o->strings[at]) return 0;
    for(uint64_t i=at;i<o->tags[10] && i-at<128;i++)
        if(!o->strings[i]) return (const char *)o->strings+at;
    return 0;
}
static bool dynamic89(Obj89 *o,const uint8_t *data,size_t n,bool library)
{
    o->data=data;o->bias=library?LIB89:USER_BASE;
    if(!elf_parse_pie(data,n,&o->plan,o->bias,library)) return false;
    const uint8_t *dyn=0;
    uint64_t len=0;
    for(unsigned i=0;i<32;i++) o->tags[i]=0;
    unsigned phnum=(unsigned)le89(data+56,2);
    for(unsigned i=0;i<phnum;i++){
        const uint8_t *ph=data+le89(data+32,8)+56*i;
        if(le89(ph,4)!=2) continue;
        if(dyn) return false;
        len=le89(ph+32,8);
        if(len<16 || len>2048 || len%16 || len>le89(ph+40,8)) return false;
        dyn=view89(o,le89(ph+16,8),len);
        if(!dyn || (uint64_t)(dyn-data)!=le89(ph+8,8)) return false;
    }
    if(!dyn) return false;
    uint32_t seen=0;
    bool end=false;
    for(unsigned i=0;i<len;i+=16){
        uint64_t tag=le89(dyn+i,8),value=le89(dyn+i+8,8);
        if(!tag){end=true;break;}
        if(tag==0x6ffffffbu){if(value&~UINT64_C(0x8000001))return false;continue;}
        if(tag==0x6ffffff9u) continue; /* RELACOUNT: apply the full table */
        switch(tag){
        case 1:case 2:case 3:case 4:case 5:case 6:case 7:case 8:case 9:
        case 10:case 11:case 14:case 16:case 20:case 21:case 23:case 30: break;
        default: return false;
        }
        if(seen&(1u<<tag)) return false;
        seen|=1u<<tag;
        o->tags[tag]=value;
    }
    uint64_t *t=o->tags;
    if(!end || (t[30]&~UINT64_C(10)) || !t[4] || !t[5] || !t[6] ||
       !t[10] || t[10]>65536 || t[11]!=24) return false;
    const uint8_t *hash=view89(o,t[4],8);
    if(!hash) return false;
    unsigned buckets=(unsigned)le89(hash,4);
    o->count=(unsigned)le89(hash+4,4);
    if(!o->count || o->count>1024 || !buckets || buckets>4096 ||
       !view89(o,t[4],8+4*(buckets+o->count))) return false;
    o->strings=view89(o,t[5],t[10]);o->symbols=view89(o,t[6],24*o->count);
    if(!o->symbols || !o->strings || *o->strings) return false;
    if(library)
        return !(seen&2) && !t[2] && !t[8] && !t[7] && !t[23] &&
               match89(string89(o,t[14]),"libnull.so");
    return match89(string89(o,t[1]),"libnull.so") &&
           (!t[2] || (t[23] && t[20]==7)) && (!t[8] || (t[7] && t[9]==24));
}
static bool symbol89(const Obj89 *app,unsigned index,uint64_t *target)
{
    if(!index || index>=app->count) return false;
    const uint8_t *sym=app->symbols+24*index;
    if(le89(sym+6,2)!=0 || (sym[4]!=0x12 && sym[4]!=0x10)) return false;
    const char *name=string89(app,le89(sym,4));
    if(!name) return false;
    for(unsigned i=1;i<lib89.count;i++){
        const uint8_t *src=lib89.symbols+24*i;
        if(src[4]!=0x12 || !le89(src+6,2) || !match89(name,string89(&lib89,le89(src,4)))) continue;
        uint64_t off=le89(src+8,8);
        if(!region89(&lib89,off,1,USER_X,true)) return false;
        *target=lib89.bias+off;return true;
    }
    return false;
}
static bool map89(const Obj89 *o,const struct user_backend *b,void *space)
{
    if(!b) return true;
    for(unsigned i=0;i<o->plan.count;i++){
        const struct elf_segment *s=&o->plan.segments[i];
        if(!b->map_zero(space,s->page_base,s->page_size,s->permissions) ||
           (s->file_size && !b->load(space,s->address,o->data+s->offset,s->file_size))) return false;
    }
    return true;
}
static bool bind89(const struct user_backend *b,void *space,struct info89 *out,bool plt)
{
    const Obj89 *o=&app89;
    uint64_t len=o->tags[plt?2:8];
    if(!len) return true;
    if(len>24*512 || len%24) return false;
    const uint8_t *rel=view89(o,o->tags[plt?23:7],len);
    if(!rel) return false;
    for(unsigned i=0;i<len;i+=24){
        const uint8_t *p=rel+i;
        uint64_t where=le89(p,8),value=0,add=le89(p+16,8);
        unsigned type=(unsigned)le89(p+8,4),index=(unsigned)le89(p+12,4);
        if((where&7) || !region89(o,where,8,USER_W,false)) return false;
        if(type==8 && !plt && !index && region89(o,add,1,USER_R,false)){
            value=o->bias+add;
        }else if((plt?type==7:type==6) && !add && symbol89(o,index,&value)){
            out->imports++;
        }else return false;
        if(b && !b->load(space,o->bias+where,&value,8)) return false;
    }
    return true;
}
bool native89(const void *image,size_t n,const struct user_backend *b,void *space,struct info89 *out)
{
    if(!image || !out || n<64) return false;
    *out=(struct info89){0};
    const uint8_t *data=image;
    if(le89(data+16,2)==2){
        app89.data=data;
        if(!elf_parse(data,n,&app89.plan)) return false;
    }else{
        size_t libsize=(uintptr_t)_binary_libnull_so_end-(uintptr_t)_binary_libnull_so_start;
        if(!dynamic89(&app89,data,n,false) ||
           !dynamic89(&lib89,_binary_libnull_so_start,libsize,true)) return false;
        out->dynamic=true;
    }
    out->entry=app89.plan.entry;
    if(!map89(&app89,b,space)) return false;
    return !out->dynamic || (map89(&lib89,b,space) && bind89(b,space,out,true) && bind89(b,space,out,false));
}
/* Stack: argc, argv pointers, NULL, empty envp, AT_NULL. Entry RSP aligned 16. */
bool stack89(const struct args89 *a,const struct user_backend *b,void *space,uint64_t *rsp)
{
    if(!a || !a->count || a->count>ARGS89 || a->size>INPUT_MAX89 || (a->size && !a->bytes)) return false;
    uint64_t words[ARGS89+5]={0};
    uint64_t base=USER_TOP-4096,at=sizeof words;
    words[0]=a->count;
    if(!b->map_zero(space,USER_STACK_BASE,USER_STACK_SIZE,USER_R|USER_W)) return false;
    for(unsigned i=0;i<a->count;i++){
        const char *s=a->argv[i];size_t n=0;
        if(!s) return false;
        while(n<1024 && s[n]) n++;
        if(n==1024 || n+1>4096-at || !b->load(space,base+at,s,n+1)) return false;
        words[i+1]=base+at;at+=n+1;
    }
    if(!b->load(space,base,words,sizeof words)) return false;
    if(a->file){
        struct {uint64_t size;char path[256];} hdr={.size=a->size};
        unsigned i=0;
        while(i<255 && a->file[i]){hdr.path[i]=a->file[i];++i;}
        uint64_t size=(sizeof hdr+a->size+4095)&~UINT64_C(4095);
        if(!i || a->file[i] || !b->map_zero(space,INPUT89,size,USER_R) ||
           !b->load(space,INPUT89,&hdr,sizeof hdr) ||
           (a->size && !b->load(space,INPUT89+sizeof hdr,a->bytes,a->size))) return false;
    }
    *rsp=base;
    return true;
}
''',
'kernel/shell/native89.inc':r'''/* Invoked after session validation. Only the existing administrator shell may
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
    if(!spawn89(data,n,&launch,&id)){print_line(c,"exec: cannot map program or arguments.");goto done;}
    wait89(c,id);
done:
    if(image) kvfree(image);
    if(input) kvfree(input);
}
''',
'userspace/native/native.sh':r'''#!/usr/bin/env bash
set -euo pipefail
d=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1"
out=$(realpath "$1")
flags=(-std=c11 -m64 -Os -ffreestanding -fno-builtin -mgeneral-regs-only -fno-stack-protector -mno-red-zone -fcf-protection=none -fno-asynchronous-unwind-tables -fno-unwind-tables -Wall -Wextra -Werror)
link=(-m elf_x86_64 --hash-style=sysv -z noexecstack -z now -z separate-code -z max-page-size=4096 --build-id=none)
gcc "${flags[@]}" -fPIC -c "$d/libnull.c" -o "$out/null.o"
gcc "${flags[@]}" -fPIE -I"$d" -c "${2:-$d/nread.c}" -o "$out/app.o"
gcc -m64 -c "$d/crt.S" -o "$out/crt.o"
cd "$out"
ld "${link[@]}" -shared -Bsymbolic -z defs -soname libnull.so null.o -o libnull.so
ld "${link[@]}" -pie --no-dynamic-linker -e _start crt.o app.o -L. --no-as-needed -lnull -o nread
for f in nread libnull.so; do
  objcopy -I binary -O elf64-x86-64 -B i386:x86-64 \
    --rename-section .data=.rodata,alloc,load,readonly,data,contents "$f" "$f.blob.o"
done
''',
'userspace/native/null.h':r'''#ifndef NULLOS_C89_H
#define NULLOS_C89_H
#include <stddef.h>
#include <stdint.h>

#define O_RDONLY 0
#define STDOUT_FILENO 1
#define STDERR_FILENO 2
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2
#define EBADF 9
#define ENOENT 2
#define EINVAL 22
#define EROFS 30
#define EMFILE 24
#define ENOMEM 12
typedef long ssize_t;
typedef long off_t;
typedef int pid_t;
int *null_errno(void);
#define errno (*null_errno())
size_t strlen(const char *);
int strcmp(const char *,const char *);
void *memcpy(void *,const void *,size_t);
void *memmove(void *,const void *,size_t);
void *memset(void *,int,size_t);
int memcmp(const void *,const void *,size_t);
void *malloc(size_t);
void *calloc(size_t,size_t);
void *realloc(void *,size_t);
void free(void *);
int puts(const char *);
int putchar(int);
/* Supported conversions: %% %s %c %d %u %x. */
int printf(const char *,...);
int open(const char *,int);
int close(int);
off_t lseek(int,off_t,int);
ssize_t read(int,void *,size_t);
ssize_t write(int,const void *,size_t);
pid_t getpid(void);
int isatty(int);
int sched_yield(void);
_Noreturn void _exit(int);
#endif
''',
'userspace/native/libnull.c':r'''#include "null.h"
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
''',
'userspace/native/nread.c':r'''#include "null.h"
/* Byte/line counter: never emit the input payload to the terminal. */
int main(int argc,char **argv){
    printf("nread  |  libnull.so  |  task %d\n",getpid());
    if(argc<2){puts("Usage: exec nread --file PATH");return 0;}
    int fd=open(argv[1],O_RDONLY);
    if(fd<0){puts("No matching input. Use --file PATH.");return 2;}
    long size=lseek(fd,0,SEEK_END);
    if(size<0 || lseek(fd,0,SEEK_SET)!=0){close(fd);return 3;}
    unsigned char *buf=malloc(4096);
    if(!buf){close(fd);return 4;}
    unsigned bytes=0,lines=0,zero=0,hash=2166136261u;
    for(;;){
        ssize_t n=read(fd,buf,4096);
        if(n<0){free(buf);close(fd);return 5;}
        if(!n) break;
        for(ssize_t i=0;i<n;i++){
            lines+=buf[i]=='\n';zero+=buf[i]==0;
            hash=(hash^buf[i])*16777619u;
        }
        bytes+=(unsigned)n;
    }
    free(buf);close(fd);
    printf("%s\nBytes: %u   LF: %u   NUL: %u   FNV-1a: %x\n",argv[1],bytes,lines,zero,hash);
    return bytes==(unsigned long)size?0:6;
}
''',
'userspace/native/crt.S':r'''.section .text
.global _start
.type _start,@function
_start:
    xor %ebp,%ebp
    mov (%rsp),%rdi
    lea 8(%rsp),%rsi
    call main
    mov %eax,%edi
    call _exit@PLT
    ud2
.section .note.GNU-stack,"",@progbits
''',
'userspace/native/README.md':r'''# NullOS native SDK, 8.9 preview

Use the **NullOS** toolchain on x86-64 in Codespaces. Do not launch a guest
executable directly from a Linux shell: its interrupt ABI is different.

## Quick check (inside NullOS as root)

    elfinfo nread
    exec nread
    exec nread --file /etc/os-release
    exec nread --file /apps/pages/pages.dat
    elfinfo /bin/hello
    exec /bin/hello
    ps

The pages example requires the pages package. The original 8.5 demo
contains 393217 bytes, 768 line feeds and 197376 NULs; the last byte and
therefore the FNV-1a checksum vary by revision. The checksum is diagnostic,
not a security check. The 7.13 and 8.5 signed catalog checks are unchanged.

## Write a native app

Create a source file outside the kernel, e.g. greet.c:

    #include "null.h"

    int main(int argc, char **argv) {
        printf("Hello, %s!\n", argc > 1 ? argv[1] : "NullOS");
        return 0;
    }

Build from your repository root. The single-file SDK emits the application
under the fixed build name nread; use a fresh output directory. The public
package filename is whatever you copy it to. The embedded runtime provides
libnull.so. Do not put the library in the data package.

    bash userspace/native/native.sh build-greet/objects greet.c
    mkdir -p build-greet/files
    cp build-greet/objects/nread build-greet/files/greet
    python3 tools/npkg.py build greetings 1 build-greet/files build-greet/greetings.npkg
    python3 tools/npkg.py bundle 6 build-89/NullOS-8.9.iso build-greet/greetings.npkg

Choose a catalog number higher than any already used. The example assumes
the 8.5 demo reached sequence 5. Build on your original signing machine.
The new catalog contains only the archives you pass, the legacy hello data,
and the ISO entry. To retain other repository packages, also pass their
.npkg files, including all v2 dependencies. The existing installation
receipts do not disappear when the catalog changes. Stop the old relay and
run the generated trusted helper alongside the ISO on Windows. In NullOS:

    ast update
    ast install greetings
    ast verify greetings
    elfinfo /apps/greetings/greet
    exec /apps/greetings/greet Quota

## Application ABI

- Native ET_EXEC programs retain their existing absolute addresses.
  Native ET_DYN PIE programs and the kernel-bundled libnull.so are loaded
  into separate regions of each task. No instruction pages are writable.
  The eager linker uses DT_HASH, DT_SYMTAB, DT_STRTAB and x86-64 RELA
  JUMP_SLOT/GLOB_DAT function imports and mapped RELATIVE addresses.
  No TLS, DT_INIT, interpreters, arbitrary DSOs or Linux ABI. Runtime pages
  are private per process, not deduplicated physical pages.
- At entry RSP is 16-byte aligned; the initial stack contains argc, argv,
  a null pointer and empty envp / auxiliary vector. crt.S calls main.
  Use the supplied flags and null.h: this is not system libc. Formatting
  supports %% %s %c %x %u %d only. The per-process allocator is 64 KiB.
- exec is a synchronous, administrator-only launcher. Use trusted apps only.
  It accepts at most 12 argv entries including argv[0], split at spaces.
  --file PATH replaces all additional arguments with the path (including
  spaces) and grants a single read-only snapshot of up to 1 MiB. Without it
  the task gets no file. No host filesystem access. Syscall 5 returns the
  user virtual address of the snapshot or zero, not a kernel address.
  The snapshot header has a uint64 length followed by char path[256].
  open/read/close/lseek work against this snapshot only. File descriptors
  1/2 both write to the console; getpid returns the task identifier.
  No stdin, file writes, threads, fork or general POSIX conformance yet.
- exec takes an embedded nread, a /bin executable or a flat file inside
  a locally verified native package. It declines concurrent runnable tasks
  and gives a launch 300 user timer ticks before stopping it. The existing
  low-level spawn/run/kill/reap commands are unchanged at the shell.
  Full task isolation, failure recovery and sandbox policy are not audited.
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
        stop("8.9 installation stopped: "+str(e))

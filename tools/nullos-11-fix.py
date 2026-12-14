#!/usr/bin/env python3
"""NullOS Chapter 11 installer, revision 2. Same A/B sources as the first release.
Use --check to stage without installing. --replace-entry explicitly chooses
the bundled kernel_entry.S over a custom one. --test checks installed files.
"""
import argparse,hashlib,json,shutil,subprocess,sys,tempfile
from pathlib import Path
ENTRY='kernel/arch/x86_64/kernel_entry.S'
def stop(msg):raise SystemExit(msg)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def test(root):
    for script in ("tools/build.sh","tools/build-11.sh"):
        subprocess.run(["bash","-n",script],cwd=root,check=True)
    with tempfile.TemporaryDirectory() as td:
        obj=Path(td)/'entry.o';binary=Path(td)/'entry.bin'
        subprocess.run(['gcc','-m64','-c',ENTRY,'-o',obj],cwd=root,check=True)
        subprocess.run(['objcopy','-O','binary','-j','.text.entry',obj,binary],check=True)
        if not binary.read_bytes().startswith(b'\xeb\x08NULK0011'):
            stop('Wrong kernel entry ABI. Inspect '+ENTRY+' or use --replace-entry.')
        symbols=subprocess.check_output(['nm','-g','--defined-only',obj],text=True)
        for name in ('boot_tag11','boot_id11','kernel_entry'):
            if not any(row.split()[-1:]==[name] for row in symbols.splitlines()):
                stop('Missing entry symbol: '+name)
    print('[ OK ] Verified kernel entry ABI and boot handoff symbols.',flush=True)
    for script in ('tools/test-10.py','tools/test-11.py'):
        subprocess.run([sys.executable,'-B',script],cwd=root,timeout=240,check=True)
def patchblock(text,before,after,c_source):
    # Some old sections are substrings of the upgraded ones. Check new first.
    if text.count(after)==1 and text.replace(after,'',1).count(before)==0:return text
    if after not in text and text.count(before)==1:return text.replace(before,after,1)
    if not c_source:return None
    # Only disregard empty lines and outer indentation in complete C lines.
    lines=text.splitlines(True)
    live=[(i,v.strip()) for i,v in enumerate(lines) if v.strip()]
    clean=[v for i,v in live]
    def spans(block):
        key=[v.strip() for v in block.splitlines() if v.strip()]
        if not key:return []
        return [(live[i][0],live[i+len(key)-1][0]+1) for i in range(len(live)-len(key)+1)
                if clean[i:i+len(key)]==key]
    new=spans(after);old=spans(before)
    if len(new)==1 and all(new[0][0]<=i and j<=new[0][1] for i,j in old):return text
    if new or len(old)!=1:return None
    i,j=old[0]
    return ''.join(lines[:i])+after.strip('\n')+'\n'+''.join(lines[j:])
def transform(replace):
    out={};problems=[]
    for name,hunks in PATCH.items():
        p=Path(name)
        if name==ENTRY and replace:
            print('[ PLAN ] Use bundled Chapter 11 '+name+' (backup on install).')
            out[p]=ENTRY11
            continue
        if not p.is_file():problems.append(name+' (missing)');continue
        data=p.read_text()
        for i,(before,after) in enumerate(hunks,1):
            result=patchblock(data,before,after,p.suffix in ('.c','.h') or name.startswith('kernel/shell/'))
            if result is None:
                problems.append(name+' (unrecognized block '+str(i)+')')
                break
            data=result
        else:out[p]=data
    for name,data in ADDED.items():
        p=Path(name)
        if p.exists():
            if p.read_text().rstrip('\n')!=data.rstrip('\n'):
                problems.append(name+' (different local file)')
        else:out[p]=data
    if problems:
        stop('Not installed. Review all incompatible files:\n  '+'\n  '.join(problems)+
             ('\nUse --replace-entry only if you want the standard kernel entry.' if any(ENTRY in e for e in problems) else ''))
    return {p:data for p,data in out.items() if not p.exists() or p.read_text()!=data}
def restore(b,old):
    for name,digest in old.items():
        p=Path(name)
        if digest is not None:shutil.copy2(b/p,p)
        else:p.unlink(missing_ok=True)
def main(argv):
    cli=argparse.ArgumentParser(description=__doc__)
    opts=cli.add_mutually_exclusive_group()
    opts.add_argument('--check',action='store_true')
    opts.add_argument('--test',action='store_true')
    opts.add_argument('--undo',metavar='BACKUP')
    cli.add_argument('--replace-entry',action='store_true')
    args=cli.parse_args(argv)
    if args.replace_entry and (args.test or args.undo):stop('Use --replace-entry only for preflight or install.')
    root=Path.cwd()
    if not (root/'kernel/shell/update10.inc').is_file() or not (root/'userspace/user.ld').is_file():
        stop('Run from the working NullOS Chapter 10 or 11 source directory.')
    files=[*PATCH,*ADDED]
    for name in files:
        p=Path(name)
        if p.resolve()!=root/p or p.is_symlink() or (p.exists() and not p.is_file()):stop('Unexpected path: '+name)
    if args.undo:
        b=Path(args.undo).resolve()
        if b.parent!=root or not b.name.startswith('build-backup-11-'):stop('Use the exact backup folder.')
        old,new=json.loads((b/'manifest.json').read_text())
        if not old or old.keys()!=new.keys() or not set(old)<=set(files):stop('Invalid backup manifest.')
        for name in old:
            if (b/name).resolve()!=b/name or sha(Path(name))!=new[name] or sha(b/name)!=old[name]:
                stop('Local edit or damaged backup: '+name)
        restore(b,old);print('Pre-install sources restored.');return
    if args.test:return test(root)
    hashes={name:sha(Path(name)) for name in files}
    out=transform(args.replace_entry)
    with tempfile.TemporaryDirectory(prefix='nullos11-stage-') as td:
        stage=Path(td)
        for name in ('kernel','userspace','tools','boot'):
            shutil.copytree(name,stage/name,symlinks=True,ignore=shutil.ignore_patterns('__pycache__','*.img','*.iso','*.vdi','*.pem','*.bundle'))
        for p,src in out.items():
            if (stage/p).resolve()!=stage/p:stop('Unexpected staged link.')
            (stage/p).parent.mkdir(parents=True,exist_ok=True)
            (stage/p).write_text(src)
        test(stage)
        if not out:print('Chapter 11 already installed. Tests passed.');return
        if args.check:print('Preflight passed. Files to change:',len(out),'- nothing installed.');return
        if any(hashes[name]!=sha(Path(name)) for name in files):stop('Sources changed while testing. Retry.')
        b=Path(tempfile.mkdtemp(prefix='build-backup-11-',dir='.'))
        old={str(p):hashes[str(p)] for p in out}
        for p in out:
            if p.exists():
                (b/p).parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(p,b/p)
        (b/'manifest.json').write_text(json.dumps([old,{str(p):sha(stage/p) for p in out}]))
        try:
            for p in out:
                p.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(stage/p,p)
        except BaseException:
            restore(b,old);raise
        print('Installed NullOS 11.0. See tools/CHAPTER-11.md.')
        print('Undo sources: python3',sys.argv[0],'--undo',b.name)

ENTRY11='.section .text.entry,"ax"\n\n.global kernel_entry\n\nkernel_entry:\n    .byte 0xeb,8\n    .ascii "NULK0011"\n    movq %rdx, boot_tag11(%rip)\n    movq %rcx, boot_id11(%rip)\n\n    cli\n    cld\n\n    # Switch from the temporary bootloader stack\n    # to the dedicated kernel stack.\n    lea kernel_stack_top(%rip), %rsp\n\n    andq $-16, %rsp\n\n    # Preserve boot arguments in RDI and RSI.\n    call kernel_main\n\n    # The kernel must never return.\n1:\n    cli\n    hlt\n    jmp 1b\n\n\n.section .data,"aw"\n\n.balign 16\n\n.global boot_tag11, boot_id11\nboot_tag11: .quad 0\nboot_id11: .quad 0\nkernel_stack:\n\n    .zero 131072\n\nkernel_stack_top:\n\n\n.section .note.GNU-stack,"",@progbits'
PATCH={
'boot/main.c':[
(r'''        (KERNEL_ADDRESS + length + PAGE_SIZE - 1)
        & ~(PAGE_SIZE - 1);

    line(1, "Starting kernel...");

    void (*kernel_entry)(uint64_t, uint64_t) =
        (void (*)(uint64_t, uint64_t))(uintptr_t)kernel;

    kernel_entry(first_free, memory_limit);

    line(2, "Kernel returned.");
}''',r'''        (KERNEL_ADDRESS + length + PAGE_SIZE - 1)
        & ~(PAGE_SIZE - 1);

    line(1, "Starting kernel...");

    void (*kernel_entry)(uint64_t, uint64_t, uint64_t, uint64_t) =
        (void (*)(uint64_t, uint64_t, uint64_t, uint64_t))(uintptr_t)kernel;

    kernel_entry(first_free, memory_limit, 0, 0);

    line(2, "Kernel returned.");
}'''),
],
'kernel/arch/x86_64/kernel_entry.S':[
(r'''.section .text.entry,"ax"

.global kernel_entry

kernel_entry:

    cli
    cld

    # Switch from the temporary bootloader stack
''',r'''.section .text.entry,"ax"

.global kernel_entry

kernel_entry:
    .byte 0xeb,8
    .ascii "NULK0011"
    movq %rdx, boot_tag11(%rip)
    movq %rcx, boot_id11(%rip)

    cli
    cld

    # Switch from the temporary bootloader stack
'''),
(r'''
.section .data,"aw"

.balign 16

kernel_stack:

    .zero 131072

kernel_stack_top:
''',r'''
.section .data,"aw"

.balign 16

.global boot_tag11, boot_id11
boot_tag11: .quad 0
boot_id11: .quad 0
kernel_stack:

    .zero 131072

kernel_stack_top:
'''),
],
'kernel/drivers/ata.c':[
(r'''        buffer
    );
}


/* Public sector write operation */

bool ata_write_sector(
    uint32_t lba,
    const void *buffer
)
{
    /*
     * Prevent writes to the reserved
     * bootloader and kernel regions.
     */

    if (
        !buffer ||
        lba < ATA_FS_START ||
        !active.sectors ||
        !begin(&active, lba, true)
    ) {
        return false;
    }


    const uint8_t *p = buffer;


    for (
        unsigned i = 0;
''',r'''        buffer
    );
}


/* File writes remain confined to NullFS. The private boot writer below
 * validates the inactive slot, release and handoff before invoking this. */
static bool write_internal11(uint32_t lba,const void *buffer,bool flush)
{
    if (!buffer || !active.sectors || !begin(&active,lba,true)) return false;
    const uint8_t *p = buffer;


    for (
        unsigned i = 0;
'''),
(r'''
    if (!phase(&active, false))
        return false;


    /* Flush drive write cache */

    outb(
        active.base + REG_COMMAND,

''',r'''
    if (!phase(&active, false))
        return false;


    if (!flush) return true;
    /* Flush drive write cache */

    outb(
        active.base + REG_COMMAND,

'''),
(r'''

    delay(&active);

    return phase(&active, false);
}''',r'''

    delay(&active);

    return phase(&active, false);
}

bool ata_write_sector(uint32_t lba,const void *buffer)
{
    return lba>=ATA_FS_START && write_internal11(lba,buffer,true);
}

#include "slots11.inc"
'''),
],
'kernel/mm/pmm.c':[
(r'''    }

    return false;
}

bool pmm_free_page(uint64_t address)
{
    if (
        !initialized ||
        address >= PMM_ADDRESS_LIMIT ||
''',r'''    }

    return false;
}

/* As with pmm_alloc_page, caller serializes PMM use. Only the low
 * identity-mapped, managed region is eligible. Free one page at a time. */
bool pmm_run11(unsigned count,uint64_t *address)
{
    if(!address || !initialized || !count || count>stats.free_pages) return false;
    unsigned run=0;
    for(uint64_t i=1;i<PMM_PAGE_COUNT;i++){
        if(!bit_get(managed,i) || bit_get(allocated,i)){run=0;continue;}
        if(++run!=count) continue;
        uint64_t first=i+1-count;
        for(uint64_t j=first;j<=i;j++) bit_set(allocated,j,true);
        stats.free_pages-=count;stats.allocated_pages+=count;
        *address=first*PMM_PAGE_SIZE;
        return true;
    }
    return false;
}

bool pmm_free_page(uint64_t address)
{
    if (
        !initialized ||
        address >= PMM_ADDRESS_LIMIT ||
'''),
],
'kernel/mm/pmm.h':[
(r'''
bool pmm_ready(void);

bool pmm_alloc_page(uint64_t *address);

bool pmm_free_page(uint64_t address);

bool pmm_get_stats(
    struct pmm_stats *out
);
''',r'''
bool pmm_ready(void);

bool pmm_alloc_page(uint64_t *address);

bool pmm_run11(unsigned count,uint64_t *address);

bool pmm_free_page(uint64_t address);

bool pmm_get_stats(
    struct pmm_stats *out
);
'''),
],
'kernel/shell/ast.inc':[
(r'''    {"pkg", "pkg list|status|info NAME|search [NAME]|install NAME", "Read records or install signed data."},
    {"config", "config [hostname|clock] [VALUE]", "View settings. Only root can change them."},
    {"install","install NAME","Install signed data; NPKG files go into /apps/NAME."},
    {"verify","verify NAME","Verify a local NPKG against its signed catalog."},
    {"remove","remove NAME","Remove an unmodified NPKG and its receipt."},
    {"update","update [--plan | --index]","Preview, sync only, or apply signed updates."},
    {"deps","deps NAME","List repository revision and direct requirements."},
    {"installed","installed NAME","Read installed revision and requirements offline."},
    {"upgrade","upgrade [NAME]","Upgrade named package or show system ISO staging details."},
    {"get","get NAME","Verify and cache a signed data package."},
''',r'''    {"pkg", "pkg list|status|info NAME|search [NAME]|install NAME", "Read records or install signed data."},
    {"config", "config [hostname|clock] [VALUE]", "View settings. Only root can change them."},
    {"install","install NAME","Install signed data; NPKG files go into /apps/NAME."},
    {"verify","verify NAME","Verify a local NPKG against its signed catalog."},
    {"remove","remove NAME","Remove an unmodified NPKG and its receipt."},
    {"boot","boot [status|stage]","List VDI slots or retry a kernel update."},
    {"update","update [--plan | --index]","Preview, sync only, or apply signed updates."},
    {"deps","deps NAME","List repository revision and direct requirements."},
    {"installed","installed NAME","Read installed revision and requirements offline."},
    {"upgrade","upgrade [NAME]","Upgrade named package or show system ISO staging details."},
    {"get","get NAME","Verify and cache a signed data package."},
'''),
(r'''        if(!nname(rest)){print_line(c,"Expected a package name.");return;}
        if(equal(arg,"install")) package713(c,rest,true,false,false);
        else nlocal(c,rest,equal(arg,"remove"),cwd);
        return;
    }
    if(equal(arg,"update")){
        if(s->uid){print_line(c,"Root required.");return;}
        if(equal(rest,"--index")){unsigned n;(void)catalog713(c,&n,true);return;}
        if(*rest && !equal(rest,"--plan")){print_line(c,"Usage: ast update [--plan | --index]");return;}
        update10(c,cwd,*rest!=0,false);return;
''',r'''        if(!nname(rest)){print_line(c,"Expected a package name.");return;}
        if(equal(arg,"install")) package713(c,rest,true,false,false);
        else nlocal(c,rest,equal(arg,"remove"),cwd);
        return;
    }
#ifndef NULLOS_77_TEST
    if(equal(arg,"boot")){
        if(s->uid){print_line(c,"Root required.");return;}
        ast_boot11(c,rest);return;
    }
#endif
    if(equal(arg,"update")){
        if(s->uid){print_line(c,"Root required.");return;}
        if(equal(rest,"--index")){unsigned n;(void)catalog713(c,&n,true);return;}
        if(*rest && !equal(rest,"--plan")){print_line(c,"Usage: ast update [--plan | --index]");return;}
        update10(c,cwd,*rest!=0,false);return;
'''),
(r'''    if(equal(arg,"config")) {ast_config(c,s,cfg,rest);return;}
    if(equal(arg,"drivers")) {ast_drivers(c,rest);return;}
    if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
    if(*rest) {ast_reference(c,arg);return;}
    if(equal(arg,"version") || equal(arg,"--version")) {
        print_line(c,"AST 2.0  |  NullOS 10.0  |  net 7.13  |  x86_64");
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
        print_line(c,"AST 2.1  |  NullOS 11.0  |  net 7.13  |  x86_64");
#if defined(NULLOS_BUILD_SERIAL) && NULLOS_BUILD_SERIAL
        metric(c,"Kernel build: ",NULLOS_BUILD_SERIAL);
#endif
    } else if(equal(arg,"info")) {
        ast_heading(c,"NullOS x86_64");
        if(cfg) {vga_write(c,"Host: ");print_line(c,cfg->hostname);}
        vga_write(c,"User: ");print_line(c,s->name);
        metric(c,"UID:  ",s->uid);
'''),
],
'kernel/shell/help.c':[
(r'''    {"AST","ast","ast help [COMMAND]","Display the AST system command reference."},
    {"AST","ast","ast info | status | version","Display host information or live statistics."},
    {"AST","ast","ast drivers [list|status]","List built-ins and available checks."},
    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update [--plan | --index]","Update apps and stage a changed ISO on the host."},
    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Processes","lx","lx APP --out /root/NEW","Save a new file after successful exit."},
    {"Processes","lx","lx APP --tty","Allow terminal input and ANSI colors for 30s."},
    {"Tools","git","git help","Git release history and local blob hashes."},
''',r'''    {"AST","ast","ast help [COMMAND]","Display the AST system command reference."},
    {"AST","ast","ast info | status | version","Display host information or live statistics."},
    {"AST","ast","ast drivers [list|status]","List built-ins and available checks."},
    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update [--plan | --index]","Update apps and stage a changed system image."},
    {"AST","ast","ast boot [status|stage]","Inspect VDI slots or retry the kernel update."},
    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Processes","lx","lx APP --out /root/NEW","Save a new file after successful exit."},
    {"Processes","lx","lx APP --tty","Allow terminal input and ANSI colors for 30s."},
    {"Tools","git","git help","Git release history and local blob hashes."},
'''),
],
'kernel/shell/update10.inc':[
(r'''{
    uint8_t saved=c->color;
    c->color=(saved&0xf0)|(ok?VGA_LIGHT_GREEN:VGA_LIGHT_RED);
    vga_write(c,ok?"[  OK  ] ":"[FAILED] ");c->color=saved;print_line(c,msg);
}
static bool rpc10(const char *op,uint8_t *code)
{
    char q[40]="U ";unsigned n;
    append85(q,op);
    if(equal(op,"CHECK")||equal(op,"ISO")){
''',r'''{
    uint8_t saved=c->color;
    c->color=(saved&0xf0)|(ok?VGA_LIGHT_GREEN:VGA_LIGHT_RED);
    vga_write(c,ok?"[  OK  ] ":"[FAILED] ");c->color=saved;print_line(c,msg);
}
#include "boot11.inc"
static bool rpc10(const char *op,uint8_t *code)
{
    char q[40]="U ";unsigned n;
    append85(q,op);
    if(equal(op,"CHECK")||equal(op,"ISO")){
'''),
(r'''    }
    uint32_t avail;
    if(!nullfs_free_count(&avail) || avail<needed) return bad85("Insufficient space for staged files.");
    up10.mode='N';
    if(!up10.login && row85(index713,tx85.indexlen,"system")){
        uint8_t code;
        if(!rpc10("CHECK",&code)) return false;
        if(code!='S' && code!='P' && code!='C') return bad85("Host ISO plan mismatch.");
        up10.mode=code;
    }
    metric(c,"Release: ",up10.serial);
    if(other) metric(c,"Legacy or raw items left unmanaged: ",other);
    if(up10.refresh || tx85.used || up10.mode=='P') print_line(c,"Files to update:");
    else print_line(c,"No file changes.");
    for(unsigned i=0;i<tx85.used;i++){
        Node85 *x=&tx85.nodes[tx85.order[i]];
        char d[48],r[68],path[104];paths85(x->now.name,0,d,r);
        for(unsigned j=0;j<x->now.nf;j++){
''',r'''    }
    uint32_t avail;
    if(!nullfs_free_count(&avail) || avail<needed) return bad85("Insufficient space for staged files.");
    up10.mode='N';
    if(!up10.login && row85(index713,tx85.indexlen,"system")){
#ifndef NULLOS_77_TEST
        if(boot_vdi11()){
            up10.mode='V';
        }else
#endif
        {
        uint8_t code;
        if(!rpc10("CHECK",&code)) return false;
        if(code!='S' && code!='P' && code!='C') return bad85("Host ISO plan mismatch.");
        up10.mode=code;
        }
    }
    metric(c,"Release: ",up10.serial);
    if(other) metric(c,"Legacy or raw items left unmanaged: ",other);
    if(up10.refresh || tx85.used || up10.mode=='P' || up10.mode=='V') print_line(c,"Files to update:");
    else print_line(c,"No file changes.");
    for(unsigned i=0;i<tx85.used;i++){
        Node85 *x=&tx85.nodes[tx85.order[i]];
        char d[48],r[68],path[104];paths85(x->now.name,0,d,r);
        for(unsigned j=0;j<x->now.nf;j++){
'''),
(r'''        path85(path,d,".npkg");vga_write(c,"  META    ");print_line(c,path);
        path85(path,d,".catalog");vga_write(c,"  META    ");print_line(c,path);
        vga_write(c,"  META    ");print_line(c,r);
    }
    if(up10.refresh) print_line(c,"  INDEX   " INDEX713);
    if(up10.mode=='P') print_line(c,"  STAGE   system.bin -> NullOS-staged/ (host ISO)");
    return true;
}
static void draw10(void)
{
''',r'''        path85(path,d,".npkg");vga_write(c,"  META    ");print_line(c,path);
        path85(path,d,".catalog");vga_write(c,"  META    ");print_line(c,path);
        vga_write(c,"  META    ");print_line(c,r);
    }
    if(up10.refresh) print_line(c,"  INDEX   " INDEX713);
    if(up10.mode=='V') print_line(c,"  CHECK   system.bin -> inactive VDI slot if changed");
    if(up10.mode=='P') print_line(c,"  STAGE   system.bin -> NullOS-staged/ (host ISO)");
    return true;
}
static void draw10(void)
{
'''),
(r'''        str85(pull+length(pull),up10.pct);append85(pull,"%");
    }else append85(pull,"no payload");
    if(up10.mode=='P'){
        copy_string(image,"Updating ISO (host staging) - ");
        str85(image+length(image),up10.iso);append85(image,"% done");
    }else if(up10.mode=='C') copy_string(image,"ISO - unchanged on host");
    else if(up10.mode=='S') copy_string(image,"ISO - already staged on host");
    else copy_string(image,up10.login?"ISO - not part of login":"ISO - not in catalog");
    vga_progress10(tx85.c,pull,image);
}
static void finish10(void)
''',r'''        str85(pull+length(pull),up10.pct);append85(pull,"%");
    }else append85(pull,"no payload");
    if(up10.mode=='P'){
        copy_string(image,"Updating ISO (host staging) - ");
        str85(image+length(image),up10.iso);append85(image,"% done");
    }else if(up10.mode=='V') copy_string(image,"VDI - kernel check after package commit");
    else if(up10.mode=='C') copy_string(image,"ISO - unchanged on host");
    else if(up10.mode=='S') copy_string(image,"ISO - already staged on host");
    else copy_string(image,up10.login?"ISO - not part of login":"ISO - not in catalog");
    vga_progress10(tx85.c,pull,image);
}
static void finish10(void)
'''),
(r'''    crypto_wipe(&up10,sizeof up10);up10.login=login;
    bool ok=connect10() && plan10() && (preview || apply10());
    finish10();tx85.progress=0;
    if(!ok) tag10(c,false,login?"Git refresh unavailable. Login continues.":"Update stopped. Check messages above.");
    else if(preview) print_line(c,"Preview only. No packages or ISO written.");
}
void ast_login10(struct vga_console *c)
{
    if(!net4.up || !net4.lease.ip){
        print_line(c,"Git check deferred: offline. Use ast update when connected.");return;
''',r'''    crypto_wipe(&up10,sizeof up10);up10.login=login;
    bool ok=connect10() && plan10() && (preview || apply10());
    finish10();tx85.progress=0;
    if(!ok) tag10(c,false,login?"Git refresh unavailable. Login continues.":"Update stopped. Check messages above.");
    else if(preview) print_line(c,"Preview only. No packages or ISO written.");
#ifndef NULLOS_77_TEST
    else if(!login && up10.mode=='V') stage11(c);
#endif
}
void ast_login10(struct vga_console *c)
{
    if(!net4.up || !net4.lease.ip){
        print_line(c,"Git check deferred: offline. Use ast update when connected.");return;
'''),
],
'tools/build.sh':[
(r''')


echo "[ BUILD ] Native PIE + libnull.so"
bash userspace/native/native.sh "$work"
objects=("$work/hello_blob.o" "$work/nread.blob.o" "$work/libnull.so.blob.o")


# Compile all kernel C and assembly sources.

''',r''')


echo "[ BUILD ] Native PIE + libnull.so"
bash userspace/native/native.sh "$work"
serial=${NULLOS_BUILD_SERIAL:-0}
[[ "$serial" =~ ^(0|[1-9][0-9]{0,9})$ ]] && ((serial<=4294967295)) || exit 1
objects=("$work/hello_blob.o" "$work/nread.blob.o" "$work/libnull.so.blob.o")


# Compile all kernel C and assembly sources.

'''),
(r'''    echo "[ BUILD ] $src"

    obj="$work/${#objects[@]}.o"

    gcc \
        -std=c11 \
        -m64 \
        -Os \
        -ffreestanding \
        -fno-pie \
''',r'''    echo "[ BUILD ] $src"

    obj="$work/${#objects[@]}.o"

    gcc \
        "-DNULLOS_BUILD_SERIAL=${serial}u" \
        -std=c11 \
        -m64 \
        -Os \
        -ffreestanding \
        -fno-pie \
'''),
],
'tools/relay10.inc':[
(r'''        require(self.match(path,size,digest),'readback failed')
        os.link(path,dest) # exclusive, no collision with mounted ISO
        self.reset()
        print('Verified host ISO staged:',dest,flush=True)
        return bytes([100])
    def serve(self,q):
        if not q.startswith(b'U '):return self.repo.serve(q)
        try:
            if q==b'U START':return self.start()
            if q==b'U STATE':return self.status()
            if q==b'U SOURCE':
                a=self.a
                label=a.git_url or ('NullPackages.bundle' if a.git_bundle else
''',r'''        require(self.match(path,size,digest),'readback failed')
        os.link(path,dest) # exclusive, no collision with mounted ISO
        self.reset()
        print('Verified host ISO staged:',dest,flush=True)
        return bytes([100])
    def chunk11(self,serial,i):
        repo,head=self.current()
        require(repo.serial==serial and self.status()==b'R','release changed')
        _,size,digest=repo.rows['system']
        offset=i*65536
        require(0<=offset<size<=24*1024*1024-1536,'bad block or ISO too large')
        if getattr(self,'cached11',None)!=(repo,head,digest):
            if head:
                ref=head+':system.bin'
                require(int(self.repo.git('cat-file','-s',ref))==size,'wrong Git ISO size')
                data=self.repo.git('cat-file','blob',ref,cap=size)
            else:data=repo.get('system')
            require(len(data)==size and sha(data)==digest,'corrupt ISO')
            self.image11=data;self.cached11=(repo,head,digest)
        return self.image11[offset:offset+65536]
    def serve(self,q):
        if not q.startswith(b'U '):return self.repo.serve(q)
        try:
            part=re.fullmatch(rb'U KERNEL ([0-9]{1,10}) ([0-9]{1,3})',q)
            if part:return self.chunk11(int(part[1]),int(part[2]))
            if q==b'U START':return self.start()
            if q==b'U STATE':return self.status()
            if q==b'U SOURCE':
                a=self.a
                label=a.git_url or ('NullPackages.bundle' if a.git_bundle else
'''),
],
'tools/test-10.py':[
(r'''    state=server.serve(b'U START')
    for _ in range(500):
        if state!=b'W':break
        time.sleep(.02);state=server.serve(b'U STATE')
    assert state==b'R' and server.serve(b'U CHECK 11')==b'P'
    assert server.serve(b'U ISO 11')[0]<100
    assert server.serve(b'U CANCEL')==b'K' and not list(server.stage.iterdir())
    assert server.serve(b'U CHECK 11')==b'P'
    steps=[server.serve(b'U ISO 11')[0] for _ in range(4)]
    assert steps==sorted(steps) and 0<steps[0]<100 and steps[-1]==100
''',r'''    state=server.serve(b'U START')
    for _ in range(500):
        if state!=b'W':break
        time.sleep(.02);state=server.serve(b'U STATE')
    assert state==b'R' and server.serve(b'U CHECK 11')==b'P'
    iso=(w/'11/NullOS.iso').read_bytes()
    pieces=[server.serve(b'U KERNEL 11 '+str(i).encode()) for i in range((len(iso)+65535)//65536)]
    assert b''.join(pieces)==iso and max(map(len,pieces))==65536
    with contextlib.redirect_stdout(io.StringIO()):
        for q in [b'U KERNEL 10 0',b'U KERNEL 11 999',b'U KERNEL 11 -1']:
            assert server.serve(q)==b''
    print('PASS: pinned ISO chunks from Git, stale release and invalid ranges rejected',flush=True)
    assert server.serve(b'U CHECK 11')==b'P'
    assert server.serve(b'U ISO 11')[0]<100
    assert server.serve(b'U CANCEL')==b'K' and not list(server.stage.iterdir())
    assert server.serve(b'U CHECK 11')==b'P'
    steps=[server.serve(b'U ISO 11')[0] for _ in range(4)]
    assert steps==sorted(steps) and 0<steps[0]<100 and steps[-1]==100
'''),
],
}
ADDED={
'boot/prompt11.inc':r'''    # Two seconds to request a specific verified slot, once.
    sti
    movw $text11, %si
1:
    lodsb
    testb %al, %al
    jz 2f
    movb $0x0e, %ah
    xorw %bx, %bx
    int $0x10
    jmp 1b
2:
    movw 0x046c, %ax
    movw %ax, ticks11
3:
    movb $1, %ah
    int $0x16
    jz 4f
    xorw %ax, %ax
    int $0x16
    andb $0xdf, %al
    cmpb $65, %al
    je 5f
    cmpb $66, %al
    je 5f
4:
    movw 0x046c, %ax
    subw ticks11, %ax
    cmpw $37, %ax
    jb 3b
    jmp enter_long
5:
    movb %al, key11
    jmp enter_long
ticks11: .word 0
key11: .byte 0
text11: .asciz "NullOS 11: press A or B once, or wait for newest verified kernel."
''',
'boot/slots11.c':r'''#include "../kernel/security/slot11.h"
static void line11(unsigned row,const char *s)
{
    volatile uint16_t *p=(volatile uint16_t *)0xb8000+80*row;
    while(*s) *p++=0x0700|(uint8_t)*s++;
}
void boot_main(uint32_t limit,unsigned key)
{
    uint8_t *a=(uint8_t *)0x200000,*b=a+SPAN11*512;
    unsigned n;
    line11(2,"Verifying signed slots...");
    int slot=choose11(a,b,key,&n);
    if(slot<0){line11(3,"No valid kernel. Use the recovery ISO or original VDI.");return;}
    const uint8_t *h=slot?b:a;
    uint64_t tag=((uint64_t)(MAGIC11+slot)<<32)|be713(h+20);
    const uint8_t *src=h+HEADER11+ISO_KERNEL11;
    line11(3,slot?"Starting NullOS from B":"Starting NullOS from A");
    /* Destination is always below source, including overlapping slot A. */
    for(unsigned i=0;i<n;i++) ((volatile uint8_t *)a)[i]=src[i];
    void (*entry)(uint64_t,uint64_t,uint64_t,uint64_t)=(void *)(uintptr_t)a;
    entry((0x200000ull+n+4095)&~4095ull,limit,tag,DISK_ID11);
}
''',
'kernel/drivers/boot11.h':r'''#pragma once
#include <stdint.h>
#include <stdbool.h>
typedef bool (*pull11)(void *,unsigned,unsigned,uint8_t *,unsigned);
typedef void (*progress11)(void *,const char *,unsigned);
typedef struct {
    unsigned running,revision[2];
} Boot11;
bool boot_info11(Boot11 *);
bool boot_vdi11(void);
const char *boot_stage11(const uint8_t *,unsigned,pull11,progress11,void *,bool *);
''',
'kernel/drivers/slots11.inc':r'''/* Private to ata.c: callers can supply only a signed catalog and a reader.
 * There is deliberately no public write-to-boot-area interface. */
#include "boot11.h"
#include "../mm/pmm.h"
#include "../security/slot11.h"
extern uint64_t boot_tag11,boot_id11;
_Static_assert(BASE11+2*SPAN11==ATA_FS_START,"A/B must end at NullFS");
static unsigned current11(void){return (unsigned)(boot_tag11>>32)-MAGIC11;}
bool boot_vdi11(void){return current11()<2 && (unsigned)boot_tag11 && boot_id11;}
static unsigned base11(unsigned slot){return BASE11+slot*SPAN11;}
static bool read_back11(unsigned slot,unsigned offset,uint8_t *out,unsigned n)
{
    if(slot>1 || offset>=SPAN11 || n>SPAN11-offset) return false;
    for(unsigned i=0;i<n;i++)
        if(!ata_read_sector(base11(slot)+offset+i,out+512*i)) return false;
    return true;
}
typedef struct { uint8_t h[2][HEADER11]; const uint8_t *row[2]; } Pair11;
static bool pair11(Pair11 *p,Boot11 *info)
{
    uint8_t marker[512];
    if(!boot_vdi11() || !ata_read_sector(33,marker) ||
       !crypto_equal(marker,(const uint8_t *)"NULVDI11",8) ||
       !crypto_equal(marker+8,(const uint8_t *)&boot_id11,8)) return false;
    info->running=current11();
    for(unsigned i=0;i<2;i++){
        if(!read_back11(i,0,p->h[i],3)) return false;
        p->row[i]=row11(p->h[i]);
        info->revision[i]=p->row[i]?be713(p->row[i]+24):0;
    }
    return info->revision[info->running]==(unsigned)boot_tag11;
}
bool boot_info11(Boot11 *out)
{
    Pair11 p;
    return pair11(&p,out);
}
static bool store11(unsigned slot,unsigned offset,const uint8_t *data,bool flush)
{
    if(!boot_vdi11() || slot!=(current11()^1u) || offset>=SPAN11) return false;
    return write_internal11(base11(slot)+offset,data,flush);
}
static bool matches11(unsigned slot,const uint8_t *r,uint8_t *buf)
{
    return read_back11(slot,3,buf,be713(r+28)/512) && kernel11(r,buf);
}
static const char *transfer11(Pair11 *p,Boot11 *info,const uint8_t *r,
    const uint8_t *cat,unsigned n,uint8_t *buf,pull11 pull,progress11 show,void *ctx)
{
    unsigned src=info->running,dst=src^1u,serial=be713(r+24),size=be713(r+28);
    if(info->revision[dst]==serial){
        show(ctx,"Checking previously staged image",0);
        if(matches11(dst,r,buf)) return 0;
    }
    show(ctx,"Checking running slot on disk",0);
    if(!matches11(src,p->row[src],buf)) return "Running kernel copy damaged; no write attempted.";
    unsigned prev=0;
    show(ctx,"Downloading signed ISO",0);
    for(unsigned off=0;off<size;){
        unsigned part=size-off>65536?65536:size-off;
        if(!pull(ctx,serial,off/65536,buf+off,part)) return "Download failed. Check the Chapter 11 helper.";
        off+=part;
        unsigned pct=100*off/size;
        if(pct!=prev){show(ctx,"Downloading signed ISO",pct);prev=pct;}
    }
    if(!kernel11(r,buf)) return "Rejected ISO hash, layout, checksum or kernel ABI.";
    uint8_t h[HEADER11]={0},check[HEADER11];
    /* Invalidate the inactive header and flush before changing its payload. */
    if(!store11(dst,0,h,true) || !read_back11(dst,0,check,1) || !crypto_equal(check,h,512))
        return "Cannot invalidate inactive slot.";
    unsigned count=size/512;
    prev=0;show(ctx,"Writing inactive slot",0);
    for(unsigned i=0;i<count;i++){
        if(!store11(dst,i+3,buf+i*512,i+1==count)) return "Slot write failed.";
        unsigned pct=(i+1)*100/count;
        if(pct!=prev){show(ctx,"Writing inactive slot",pct);prev=pct;}
    }
    show(ctx,"Verifying disk readback",0);
    if(!matches11(dst,r,buf)) return "Slot readback failed.";
    for(unsigned j=0;j<8;j++) h[j]="NULAB011"[j];
    h[8]=(uint8_t)n;h[9]=(uint8_t)(n>>8);
    for(unsigned j=0;j<n;j++) h[16+j]=cat[j];
    if(!store11(dst,1,h+512,false) || !store11(dst,2,h+1024,true) ||
       !store11(dst,0,h,true) || !read_back11(dst,0,check,3) || !crypto_equal(h,check,HEADER11))
        return "Commit uncertain. Check ast boot status before reboot.";
    show(ctx,"Verifying disk readback",100);
    return 0;
}
const char *boot_stage11(const uint8_t *cat,unsigned n,pull11 pull,progress11 show,
                         void *ctx,bool *pending)
{
    Pair11 p;Boot11 info;
    *pending=false;
    const uint8_t *r=system11(cat,n);
    if(!r) return "Invalid signed system row or ISO too large.";
    if(!pair11(&p,&info)) return "Boot disk or running header mismatch.";
    unsigned serial=be713(r+24),size=be713(r+28);
    for(unsigned i=0;i<2;i++){
        if(!p.row[i]) continue;
        if(serial<info.revision[i]) return "Refusing older system release.";
        if(serial==info.revision[i] && (little11(p.h[i]+8)!=n || !crypto_equal(cat,p.h[i]+16,n)))
            return "Conflicting signed release.";
        if(be713(p.row[i]+28)>size) size=be713(p.row[i]+28);
    }
    unsigned other=info.running^1u;
    /* An app-only release should not wear out the fallback slot. If a
     * different newer candidate is pending, supersede it with this release. */
    if(crypto_equal(p.row[info.running]+32,r+32,32) &&
       (info.revision[other]<=info.revision[info.running] ||
        crypto_equal(p.row[other]+32,r+32,32))) return 0;
    uint64_t address;
    unsigned pages=(size+4095)/4096;
    if(!pmm_run11(pages,&address)) return "Not enough contiguous RAM for ISO.";
    const char *why=transfer11(&p,&info,r,cat,n,(uint8_t *)(uintptr_t)address,pull,show,ctx);
    for(unsigned j=0;j<pages;j++) (void)pmm_free_page(address+4096ull*j);
    *pending=!why;
    return why;
}
''',
'kernel/security/slot11.h':r'''#pragma once
#include "release.h"
#include "crypto.h"

/* Shared, byte-oriented disk format. Never rely on compiler struct packing. */
enum { BASE11=32768, SPAN11=49152, HEADER11=1536, LIMIT11=SPAN11*512-HEADER11,
       ISO_KERNEL11=33*2048, MAGIC11=0x41423110 };
static inline unsigned little11(const uint8_t *p)
{
    return p[0]|(unsigned)p[1]<<8|(unsigned)p[2]<<16|(unsigned)p[3]<<24;
}
static inline const uint8_t *system11(const uint8_t *cat,unsigned n)
{
    if(!catalog_ok(cat,n)) return 0;
    for(unsigned j=8;j<n-256;j+=64){
        const uint8_t *r=cat+j;
        if(!crypto_equal(r,(const uint8_t *)"system",7)) continue;
        unsigned len=be713(r+28);
        if(be713(r+24)!=be713(cat+4) || len<=ISO_KERNEL11 || len>LIMIT11 || len%2048)
            return 0;
        return r;
    }
    return 0;
}
static inline const uint8_t *row11(const uint8_t *h)
{
    if(!crypto_equal(h,(const uint8_t *)"NULAB011",8)) return 0;
    return system11(h+16,little11(h+8));
}
/* The signed ISO must use NullOS's exact layout and the A/B handoff ABI. */
static inline unsigned kernel11(const uint8_t *row,const uint8_t *iso)
{
    if(!row) return 0;
    unsigned size=be713(row+28);
    const uint8_t *h=iso+32*2048,*k=iso+ISO_KERNEL11;
    if(!payload_ok(row,iso,size) ||
       !crypto_equal(iso+32769,(const uint8_t *)"CD001",5) ||
       little11(h)!=0x314b534e || little11(h+12)) return 0;
    unsigned n=little11(h+4),sum=0;
    if(n<11 || n>size-ISO_KERNEL11 || size-ISO_KERNEL11-n>=2048 ||
       k[0]!=0xeb || k[1]!=8 || !crypto_equal(k+2,(const uint8_t *)"NULK0011",8)) return 0;
    for(unsigned j=0;j<n;j++) sum+=k[j];
    return sum==little11(h+8)?n:0;
}
static inline int choose11(const uint8_t *a,const uint8_t *b,unsigned key,unsigned *length)
{
    const uint8_t *ra=row11(a),*rb=row11(b);
    unsigned x=kernel11(ra,a+HEADER11),y=kernel11(rb,b+HEADER11);
    if(!x && !y) return -1;
    if(y && (!x || key=='B' || (key!='A' && be713(rb+24)>be713(ra+24)))){
        *length=y;return 1;
    }
    *length=x;return 0;
}
''',
'kernel/shell/boot11.inc':r'''#ifndef NULLOS_77_TEST
#include "../drivers/boot11.h"
static bool fetch11(void *ctx,unsigned serial,unsigned block,uint8_t *out,unsigned want)
{
    char q[48]="U KERNEL ";unsigned got;
    str85(q+length(q),serial);append85(q," ");str85(q+length(q),block);append85(q,"\n");
    if(!fetch713(ctx,q,want,&got,false) || got!=want) return false;
    for(unsigned i=0;i<got;i++) out[i]=bytes713[4+i];
    return true;
}
static void display11(void *ctx,const char *phase,unsigned pct)
{
    char msg[80]="";
    copy_string(msg,phase);append85(msg," - ");
    str85(msg+length(msg),pct);append85(msg,"%");
    vga_progress10(ctx,"NullOS / signed boot update",msg);
}
static void stage11(struct vga_console *c)
{
    uint32_t n;
    if(!nullfs_read_file(INDEX713,index713,CAT_MAX,&n)){
        tag10(c,false,"No catalog. Run ast update first.");return;
    }
    bool pending;
    vga_putc(c,'\n');display11(c,"Checking release",0);
    const char *why=boot_stage11(index713,n,fetch11,display11,c,&pending);
    display11(c,why?"Stopped":pending?"Verified next boot":"Already current",why?0:100);
    vga_putc(c,'\n');
    tag10(c,!why,why?why:pending?"Verified inactive slot. Reboot to activate.":"Running ISO is current.");
    if(why) print_line(c,"No package rollback. Retry with ast boot stage.");
}
static void ast_boot11(struct vga_console *c,const char *command)
{
    if(!boot_vdi11()){
        print_line(c,"Legacy or optical boot. No slot writes. Boot the Chapter 11 VDI.");return;
    }
    if(equal(command,"stage")){stage11(c);return;}
    if(*command && !equal(command,"status")){print_line(c,"Usage: ast boot [status|stage]");return;}
    Boot11 info;
    if(!boot_info11(&info)){tag10(c,false,"Boot disk marker or running header mismatch.");return;}
    print_line(c,"Signed headers (image contents verified at boot):");
    for(unsigned i=0;i<2;i++){
        vga_write(c,i?"  B: ":"  A: ");
        if(!info.revision[i]) vga_write(c,"empty or invalid");
        else number(c,info.revision[i]);
        if(i==info.running) vga_write(c,"  running");
        else if(info.revision[i]>info.revision[info.running]) vga_write(c,"  newer candidate");
        vga_putc(c,'\n');
    }
}
#endif
''',
'tools/CHAPTER-11.md':r'''# NullOS 11.0 — boot from the VDI

Chapter 11 adds a BIOS disk loader and two signed system slots. The ISO is
still the release artifact and a recovery option. It does **not** have to
stay mounted. A changed kernel needs a reboot, not a VirtualBox media swap.

## 1. Build in Codespaces

Start with your working Chapter 10.0 tree. Put nullos-11.py in tools/.
Use your existing private signing key and firmware. Never upload the private
key. Use a fresh serial greater than the highest release you've signed or
installed; 11 and 12 are examples. Don't reuse a serial for different content.

    cd /workspaces/nullOS
    python3 tools/nullos-11.py --check
    python3 tools/nullos-11.py
    bash tools/build-11.sh 11
    python3 tools/branch10.py build-11-11/NullPackages.bundle

The last command only verifies the release locally. Use --test on the installer
to rerun tests. To restore unedited sources, use the exact --undo command
it prints. Undo does not touch releases, disks or installed apps.

Copy these files from build-11-11 to one new Windows folder:

- NullOS-11.0.iso — recovery ISO, also used by the migration program.
- NullRepo-11.py — updated localhost release helper.
- NullPackages.bundle — signed release data in a Git bundle.
- NullDisk-11.py — only if you want to migrate an offline copy.
- NullOS-11.vdi — only for a **fresh** installation with no previous users.

Keep your original disk and your backup separate. Don't commit generated
release files to main. Only run scripts from your own trusted build.

## 2. Choose one disk

Try the fresh disk in a separate test VM first. To retain your account, files
and settings, follow the migration below instead of adopting the fresh disk.

### Keep your current installation

Fully power off the old VM (not Saved). Make a backup including snapshots.
Use a new working directory on NTFS with enough space for a full raw export,
a temporary raw copy and the new VDI. If you have snapshots, the base VDI
can be stale: use the current attached medium UUID, or export a full clone
of the current state. If unsure, stop and verify which medium is current.
Do not attach any physical drives or use raw device paths.

Run PowerShell from the folder containing your freshly built NullDisk-11.py
and matching NullOS-11.0.iso. Replace the example input path with your
actual offline VDI path or current medium UUID. Do not type the command
with the example path left in place.

    $vb = "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"
    & $vb clonemedium disk "C:\VMs\NullOS\old.vdi" "$PWD\old.raw" --format RAW
    if ($LASTEXITCODE -ne 0) { throw "Export failed" }
    py -3 .\NullDisk-11.py .\old.raw .\NullOS-migrated.vdi

The converter expects a regular RAW file with NullFS at 64 MiB, not a VDI
container or a partitioned disk. It builds a new prefix and copies every byte
from 64 MiB onward, checking SHA-256, the volume layout and the VDI round trip.
The old prefix is **not** copied. Use this only for the project's standard
layout with no other data in that reserved region. Wait for the final VDI
integrity success. If a check fails, keep your old VM; do not format it.

### Fresh install

Use NullOS-11.vdi directly. Configure root on first boot. No old files or
users are present. Don't attach both disks to the same VM.

## 3. VirtualBox and Windows

Use a separate x86-64 test VM with BIOS (EFI off), NX, at least 256 MiB RAM,
a single IDE primary master disk (your new VDI), hard disk first, optical
drive empty. Keep your working Intel PRO/1000 MT Desktop NAT configuration,
cable connected and NAT localhost access enabled. The VM must be off when
changing these settings. Keep the old VM off while testing. Don't delete
the original disk.

Stop the previous release helper. From the Windows release folder:

    git --version
    py -3 .\NullRepo-11.py serve --git-bundle .\NullPackages.bundle

Leave this open. Keep the service local. The guest connects to 10.0.2.2:4713.
The optional --nano flag remains available. If you already publish signed
artifacts to nullos-releases, the alternative command is:

    py -3 .\NullRepo-11.py serve --git-url https://github.com/notquota/nullOS.git --branch nullos-releases

The source branch main isn't a signed release. Use the bundle until you
actually publish a release branch. Pushing a public release can redistribute
embedded firmware; review everything first. Nothing here pushes by default.

## 4. Boot and test a real change

Let the prompt time out. Sign in as root and run:

    ast version
    ast boot status
    ast net test
    ast update --plan
    ast update
    ast boot status

Expect build 11, A running, B empty. Confirm your home files are present if
you migrated. Preview does not install apps or write either slot. A connected
root login checks gitmini, not the kernel. Full updates require ast update.

Build the next signed release in Codespaces:

    bash tools/build-11.sh 12
    python3 tools/branch10.py build-11-12/NullPackages.bundle

A full build stamps the serial into the kernel so this tests a real change.
In bundle mode, download the new bundle completely before replacing **only**
NullPackages.bundle in the Windows folder while the relay is idle. Keep the
Chapter 11 helper, original VDI and recovery ISO. Run in NullOS:

    ast update --plan
    ast update
    ast boot status

Watch for the app file list, download, inactive-slot write and disk readback.
Only after a verified result should you restart the VM, with no media changes.
After restart, ast version should show build 12 and ast boot status should
show B running, A still at 11. For one boot of the previous kernel press A
during the two-second selection prompt. It is not a permanent rollback.

If a transfer fails, check the network and helper, then run ast boot stage to
retry the locally accepted signed catalog, or ast update to refresh first.
A signed release with the same ISO normally skips slot writes. For an app-only
build reuse the exact running ISO, e.g. after build 12:

    bash tools/release-10.sh 13 build-11-12/NullOS-11.0.iso
    python3 tools/branch10.py build-10-13/NullPackages.bundle

Use that bundle with the existing Chapter 11 helper. The old command's output
folder and ISO filename retain Chapter 10 names; the copied ISO bytes are
unchanged. Keep any additional .npkg inputs you want listed in your releases.

## What is and is not protected

- The loader reads both 24 MiB slots before launching the newest valid signed
  catalog. Each slot stores a 1,536-byte header plus the exact ISO (maximum
  25,164,288 bytes before ISO block alignment). A starts at 16 MiB, B at
  40 MiB. NullFS still starts at 64 MiB. Boot reads 48 MiB even if B is empty.
- Signature, SHA-256, ISO layout, kernel entry ABI and checksum are checked.
  This is not hardware Secure Boot: the BIOS loader itself is not authenticated
  and requires a trusted initial VDI. Don't change the signing key in place.
- Disk staging checks the disk marker, running slot and signed image, then
  invalidates the inactive header, writes the payload, flushes, reads back and
  commits its header last. Normal ATA writes remain restricted to NullFS.
  Keep only one NullOS disk attached. A clone shares its template identifier.
- A corrupted image can fall back to the other valid slot. A signed kernel
  that hangs after launch requires manual slot selection. Both images share
  NullFS: booting an older kernel does not undo any user or package changes.
  Disk I/O failure, broken loader, or two invalid slots may require the original
  VDI or recovery ISO. Optical boots do not perform A/B writes.
- Packages commit before the separate kernel step. A failed kernel stage does
  not undo successful package updates. The fallback slot is reused on a later
  upgrade; it is not a historical archive. Keep independent backups.
- No live kernel patching, automatic reboot, native upstream Git or Wi-Fi
  driver change. The host helper still performs the Git fetch.
''',
'tools/build-11.sh':r'''#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
serial=${1:?usage: bash tools/build-11.sh NEW_SERIAL [extra.npkg ...]}
shift
if ! [[ $serial =~ ^[1-9][0-9]{0,9}$ ]] || ((serial<2 || serial>4294967295)); then
    echo "Invalid release serial" >&2; exit 1
fi
test -f "$HOME/.config/nullos/release713.pem" || {
    echo "Missing your existing 7.13 signing key. Do not replace it." >&2; exit 1; }
out=build-11-$serial
mkdir "$out"
bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
NULLOS_BUILD_SERIAL=$serial bash tools/build.sh "$out" 1024
bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-11.0.iso"
python3 tools/publish10.py "$serial" "$out/NullOS-11.0.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$@"
python3 -B tools/disk11.py "$out"
''',
'tools/check11.c':r'''#include <stdio.h>
#include "kernel/security/slot11.h"
static uint8_t image[LIMIT11];
int main(void)
{
    uint8_t h[HEADER11];
    if(fread(h,1,sizeof h,stdin)!=sizeof h) return 1;
    const uint8_t *r=row11(h);
    if(!r){fputs("Invalid system catalog or mismatched kernel public key.\n",stderr);return 1;}
    unsigned size=be713(r+28);
    if(fread(image,1,size,stdin)!=size || fgetc(stdin)!=EOF || !kernel11(r,image)){
        fputs("Kernel ISO failed the loader checks.\n",stderr);return 1;
    }
    puts("[ OK ] Signed ISO passed disk loader verification.");
    return 0;
}
''',
'tools/disk11.py':r'''"""Produce a new, verified A/B VDI. Does not edit the ISO boot path."""
from pathlib import Path
import base64,hashlib,runpy,secrets,struct,subprocess as sp,sys,tempfile
def need(ok,why):
    if not ok:raise ValueError(why)
flags='-m64 -std=c11 -ffreestanding -fno-pie -fno-stack-protector -mno-red-zone -mgeneral-regs-only -Os -ffunction-sections -fdata-sections -Wall -Wextra -Werror'.split()
def loader(w,disk_id):
    entry=Path('boot/entry.S').read_text()
    a=entry.index('    movw $1, chunk')
    b=entry.index('    # Enable A20.',a)
    entry=entry[:a]+'    movl $98304, remaining\n\n'+entry[b:]
    for old,new in [
        ('movl $32769, lba','movl $32768, lba'),
        ('    jnz load_chunk','    jnz load_chunk\n.include "prompt11.inc"'),
        ('    movl length(%rip), %edi\n    movl checksum(%rip), %esi\n    movl memory_limit(%rip), %edx',
         '    movl memory_limit(%rip), %edi\n    movzbl key11(%rip), %esi')]:
        need(entry.count(old)==1,'unexpected stage two: '+old)
        entry=entry.replace(old,new)
    entryfile=w/'disk.S';entryfile.write_text(entry)
    objs=[]
    for src in [entryfile,'slots11.c','../kernel/security/release.c','../kernel/security/crypto.c']:
        o=w/(Path(src).stem+'.o')
        sp.run(['gcc',*flags,'-DDISK_ID11='+str(disk_id)+'ULL','-c',src,'-o',o],cwd='boot',check=True)
        objs.append(o)
    sp.run(['ld','-m','elf_x86_64','--gc-sections','-T','boot/stage2.ld',*objs,'-o',w/'ab.elf'],check=True)
    sp.run(['objcopy','-O','binary',w/'ab.elf',w/'ab.bin'],check=True)
    code=(w/'ab.bin').read_bytes()
    need(0<len(code)<=16384,'stage two too large')
    print('[ OK ] A/B stage two:',len(code),'of 16384 bytes',flush=True)
    return code.ljust(16384,b'\0')
def header(cat):
    need(328<=len(cat)<=1288,'invalid catalog length')
    return (struct.pack('<8sII',b'NULAB011',len(cat),0)+cat).ljust(1536,b'\0')
def build(out):
    iso=out/'NullOS-11.0.iso'
    raw=out/'boot/nullos.img'
    need(iso.stat().st_size<=24*1024**2-1536,'ISO exceeds slot; do not distribute')
    image=iso.read_bytes()
    h=header((out/'https/index.bin').read_bytes())
    with raw.open('rb') as f:first=f.read(512)
    need(first[510:]==b'\x55\xaa','bad boot sector')
    with tempfile.TemporaryDirectory() as td:
        w=Path(td).resolve()
        disk_id=secrets.randbits(64) or 1
        prefix=first+loader(w,disk_id)+struct.pack('<8sQ',b'NULVDI11',disk_id)
        sp.run(['gcc','-I.','-Os','-Wall','-Wextra','-Werror','tools/check11.c',
            'kernel/security/release.c','kernel/security/crypto.c','-o',w/'verify'],check=True)
        sp.run([w/'verify'],input=h+image,check=True)
    name=out/'NullDisk-11.py'
    text=Path('tools/make-vdi.py').read_text().split('def main():')[0]
    need('def convert_to_vdi(' in text and 'def main(' not in text,'unexpected converter')
    with name.open('x') as f:
        f.write(text)
        for key,value in [('PREFIX',base64.b64encode(prefix)),('HEADER',base64.b64encode(h)),
                          ('ISO_HASH',hashlib.sha256(image).hexdigest()),('ISO_LENGTH',len(image))]:
            f.write(key+'='+repr(value)+'\n')
        f.write(Path('tools/migrate11.inc').read_text())
    runpy.run_path(str(name))['migrate'](raw,out/'NullOS-11.vdi',iso)
    print('[ OK ] Fresh VDI:',out/'NullOS-11.vdi')
    print('Optional offline RAW migration tool:',name)
if __name__=='__main__':build(Path(sys.argv[1]))
''',
'tools/migrate11.inc':r'''# Called only on an offline RAW export (not a live VDI). No in-place mode.
import hashlib,base64
def migrate(raw,target,iso):
    check(raw.is_file() and not raw.is_symlink() and raw.suffix.lower() in ('.raw','.img'),
          "Expected a regular, offline RAW file")
    check(not target.exists() and not target.is_symlink() and target.suffix.lower()=='.vdi',
          "Choose a new .vdi path")
    size=raw.stat().st_size
    check(FS<size<=128*1024*MIB and not size%MIB,"Unsupported disk size")
    check(iso.is_file() and iso.stat().st_size==ISO_LENGTH,"Missing or wrong ISO")
    image=iso.read_bytes()
    check(hashlib.sha256(image).hexdigest()==ISO_HASH,"Wrong ISO for this release")
    with raw.open("rb") as src, tempfile.TemporaryDirectory(dir=target.parent) as wd:
        check(read_at(src,FS,8)==b"NULLFS01","Not a NullFS disk at 64 MiB")
        check(read_at(src,33*512,8)!=b"NULVDI11","Already A/B. Use ast update.")
        copy=Path(wd)/'offline.img'
        h=hashlib.sha256()
        with copy.open('xb') as f:
            f.write(base64.b64decode(PREFIX,validate=True))
            f.seek(16*MIB)
            f.write(base64.b64decode(HEADER,validate=True))
            f.write(image)
            f.seek(FS);src.seek(FS)
            for _ in range((size-FS)//MIB):
                data=src.read(MIB)
                check(len(data)==MIB,"Short disk read")
                h.update(data)
                if data==bytes(MIB):f.seek(MIB,1)
                else:f.write(data)
            f.truncate(size);f.flush();os.fsync(f.fileno())
        check(prepare_disk(copy)==size,"NullFS validation failed")
        after=hashlib.sha256()
        with copy.open('rb') as f:
            f.seek(FS)
            for block in iter(lambda:f.read(MIB),b''):after.update(block)
        check(after.digest()==h.digest(),"NullFS bytes changed")
        print("[ OK ] NullFS unchanged:",h.hexdigest())
        convert_to_vdi(copy,target,size)
if __name__=="__main__":
    if len(sys.argv)!=3:sys.exit("Usage: NullDisk-11.py offline.raw NEW.vdi")
    migrate(Path(sys.argv[1]),Path(sys.argv[2]),Path(__file__).with_name("NullOS-11.0.iso"))
''',
'tools/model11.c':r'''/* Host model: the production slot writer with RAM instead of ATA I/O. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "kernel/drivers/ata.h"
#include "kernel/security/slot11.h"
uint64_t boot_tag11,boot_id11=12345;
static uint8_t disk[ATA_FS_START*512],ram[SPAN11*512],candidate[SPAN11*512];
static uint8_t *a=disk+BASE11*512,*b=disk+(BASE11+SPAN11)*512;
static int fault=-1,alter,failnet;
static unsigned writes,held;
bool ata_read_sector(uint32_t lba,void *out)
{
    assert(lba<ATA_FS_START);
    memcpy(out,disk+lba*512,512);return true;
}
static bool write_internal11(uint32_t lba,const void *data,bool flush)
{
    unsigned running=(unsigned)(boot_tag11>>32)-MAGIC11;
    assert(lba<ATA_FS_START && lba>=BASE11 && (lba-BASE11)/SPAN11==(running^1u));
    if(!((lba-BASE11)%SPAN11)) assert(flush);
    if((int)writes++==fault) return false;
    memcpy(disk+lba*512,data,512);
    if(alter && (lba-BASE11)%SPAN11==3) disk[lba*512]^=1;
    return true;
}
#include "kernel/drivers/slots11.inc"
bool pmm_run11(unsigned n,uint64_t *addr){
    assert(!held && n*4096<=sizeof ram);held=n;*addr=(uintptr_t)ram;return true;
}
bool pmm_free_page(uint64_t address){
    assert(held && address>=(uintptr_t)ram && address<(uintptr_t)(ram+sizeof ram));
    held--;return true;
}
static void show(void *c,const char *s,unsigned p){(void)c;assert(s && p<=100);}
static bool pull(void *ctx,unsigned serial,unsigned block,uint8_t *out,unsigned size){
    (void)ctx;
    assert(serial==be713(candidate+20) && block*65536+size<=LIMIT11);
    memcpy(out,candidate+HEADER11+block*65536,size);
    if(failnet==1) out[0]^=1;
    return failnet!=2;
}
static void load(const char *file,uint8_t *dst){
    FILE *f=fopen(file,"rb");assert(f);
    size_t n=fread(dst,1,SPAN11*512,f);assert(n>HEADER11 && fgetc(f)==EOF);fclose(f);
    const uint8_t *r=row11(dst);
    assert(r && n==be713(r+28)+HEADER11 && kernel11(r,dst+HEADER11));
}
static int pick(unsigned key){unsigned n=0;return choose11(a,b,key,&n);}
static void stage(int ok,int expect){
    bool pending=false;writes=0;
    const char *why=boot_stage11(candidate+16,little11(candidate+8),pull,show,NULL,&pending);
    if((!why)!=ok) fprintf(stderr,"Unexpected result: %s\n",why?why:"success");
    assert((!why)==ok && pending==expect && !held);
}
int main(int argc,char **argv){
    assert(argc==4);
    load(argv[1],a);load(argv[2],candidate);
    unsigned old=be713(a+20),next=be713(candidate+20);
    assert(pick(0)==0 && pick('B')==0);
    a[8]^=128;assert(pick(0)==-1);a[8]^=128;
    a[16+little11(a+8)-1]^=1;assert(pick(0)==-1);a[16+little11(a+8)-1]^=1;
    stage(0,0);assert(!writes);
    boot_tag11=((uint64_t)MAGIC11<<32)|old;
    stage(0,0);assert(!writes);
    memcpy(disk+33*512,"NULVDI11",8);memcpy(disk+33*512+8,&boot_id11,8);
    for(failnet=2;failnet;failnet--){stage(0,0);assert(!writes);}
    a[HEADER11]^=1;stage(0,0);assert(!writes);a[HEADER11]^=1;
    int sectors=be713(row11(candidate)+28)/512;
    int faults[]={0,2,sectors+1,sectors+2,sectors+3};
    for(unsigned k=0;k<sizeof faults/sizeof *faults;k++){
        fault=faults[k];stage(0,0);assert(pick(0)==0);
    }
    fault=-1;alter=1;stage(0,0);assert(pick(0)==0);alter=0;
    stage(1,1);assert(writes==(unsigned)sectors+4);
    assert(pick(0)==1 && pick('A')==0 && pick('B')==1);
    stage(1,1);assert(!writes);
    b[HEADER11+40]^=1;assert(pick(0)==0);stage(1,1);assert(writes && pick(0)==1);
    boot_tag11=((uint64_t)(MAGIC11+1)<<32)|next;
    stage(1,0);assert(!writes);
    load(argv[1],candidate);stage(0,0);assert(!writes);
    load(argv[3],candidate);stage(1,1);assert(writes && pick(0)==0 && pick('B')==1);
    Boot11 info;assert(boot_info11(&info) && info.running==1 && info.revision[0]>next);
    puts("PASS: A -> B -> A, bad signature/length, wrong disk, network, torn writes, readback, manual fallback, downgrade, retry");
}
''',
'tools/test-11.py':r'''"""Local fixtures only. No real disk writes, private release key or external network."""
import hashlib,struct,subprocess as sp,sys,tempfile,shutil
from pathlib import Path
import disk11
def run(*args,**kw):sp.run(args,check=True,timeout=90,**kw)
def fixture(w,serial,key):
    payload=b'\xeb\x08NULK0011'+bytes([serial])*135791
    iso=bytearray((33+(len(payload)+2047)//2048)*2048)
    iso[32769:32774]=b'CD001'
    struct.pack_into('<4sIII',iso,32*2048,b'NSK1',len(payload),sum(payload),0)
    iso[33*2048:33*2048+len(payload)]=payload
    data=struct.pack('>4sI24sII32s',b'NUL7',serial,b'system',serial,len(iso),hashlib.sha256(iso).digest())
    sig=sp.check_output(['openssl','dgst','-sha256','-sign',key],input=data)
    p=w/str(serial);p.write_bytes(disk11.header(data+sig)+iso)
    return p
def suite(w):
    for unit in ['kernel/mm/pmm.c','kernel/drivers/ata.c','kernel/arch/x86_64/kernel_entry.S','kernel/shell/help.c']:
        run('gcc',*disk11.flags,'-c',unit,'-o',w/'unit.o')
    disk11.loader(w,42)
    key=w/'temporary.pem'
    run('openssl','genrsa','-out',key,'2048',stderr=sp.DEVNULL)
    raw=sp.check_output(['openssl','rsa','-in',key,'-noout','-modulus'],text=True).strip().split('=')[1]
    (w/'release_key.h').write_text('static const uint8_t modulus713[256]={'+','.join(map(str,bytes.fromhex(raw)))+'};\n')
    shutil.copyfile('kernel/security/release.c',w/'release.c')
    run('gcc','-std=c11','-Wall','-Wextra','-Werror','-Os','-I.','-Ikernel/security','tools/model11.c',
        w/'release.c','kernel/security/crypto.c','-o',w/'model')
    run(w/'model',*[fixture(w,i,key) for i in range(11,14)])
if __name__=='__main__':
    if not __debug__:sys.exit('Run tests without -O')
    with tempfile.TemporaryDirectory(prefix='nullos11-') as td:suite(Path(td).resolve())
''',
}
if __name__=='__main__':
    try:main(sys.argv[1:])
    except (OSError,subprocess.CalledProcessError,subprocess.TimeoutExpired) as e:
        stop('NullOS 11 installation stopped: '+str(e))

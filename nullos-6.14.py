#!/usr/bin/env python3
"""NullOS 6.14. AST is built into the command dispatcher, not a boot dependency.
Use --check to stage and compile without changing your project. Run without options to apply.
"""
from pathlib import Path
import sys, tempfile, shutil, subprocess
if sys.argv[1:] not in ([],["--check"]): raise SystemExit("Usage: python3 nullos-6.14.py [--check]")
base=Path("kernel/shell")
cc=base/"commands.c"
acl=base/"access.inc"
helpfile=base/"help.c"
ast=base/"ast.inc"
if not cc.is_file() or not acl.is_file(): raise SystemExit("Run from the NullOS 6.13.8 repository root.")
if ast.exists() or ast.is_symlink(): raise SystemExit("ast.inc exists. Nothing changed.")
changes={}
def edit(p,before,after):
    if p.is_symlink(): raise SystemExit(f"Refusing symlink: {p}")
    src=changes.get(p,p.read_text())
    if src.count(before)!=1:
        raise SystemExit(f"6.13.8 source mismatch in {p}: {before[:65]!r}. No project files changed.")
    changes[p]=src.replace(before,after,1)

changes[ast]=r'''/* NullOS 6.14. The AST prefix is not an elevation mechanism.
 * Included after access.inc so the file permission helpers are in scope. */
#include "../mm/pmm.h"
#include "../mm/heap.h"
#if __has_include("../drivers/mouse.h")
#include "../drivers/mouse.h"
#define AST_MOUSE 1
#else
#define AST_MOUSE 0
#endif

static void ast_heading(struct vga_console *c,const char *title)
{
    uint8_t color=c->color;
    vga_set_color(c,VGA_LIGHT_CYAN,VGA_BLACK);
    vga_write(c,"AST / ");
    print_line(c,title);
    c->color=color;
}

struct ast_topic { const char *cmd,*usage,*description; };
static const struct ast_topic ast_topics[] = {
    {"help", "help [COMMAND]", "List commands or show one topic."},
    {"version", "version", "Show this shell's AST release."},
    {"info", "info", "Show the host, architecture, user and home."},
    {"status", "status", "Show uptime, memory and NullFS space."},
    {"drivers", "drivers [list|status]", "List built-ins or check available devices."},
    {"pkg", "pkg [list|status|info NAME]", "Inspect local package records."},
    {"config", "config [hostname|clock] [VALUE]", "View settings. Only root can change them."},
    {"update", "update", "Report updater availability. No downloads yet."}
};

static void ast_reference(struct vga_console *c,const char *filter)
{
    ast_heading(c,"Command reference");
    bool found=false;
    for(unsigned i=0;i<sizeof ast_topics/sizeof ast_topics[0];i++) {
        const struct ast_topic *t=&ast_topics[i];
        if(*filter && !equal(t->cmd,filter)) continue;
        found=true;
        uint8_t color=c->color;
        vga_set_color(c,VGA_WHITE,VGA_BLACK);
        vga_write(c,"  ast ");print_line(c,t->usage);
        c->color=color;
        vga_write(c,"      ");print_line(c,t->description);
    }
    if(!found) print_line(c,"ast: unknown topic. Try ast help.");
}

static void ast_status(struct vga_console *c)
{
    struct pmm_stats mem;
    struct heap_stats heap;
    struct nullfs_volume volume;
    uint32_t blocks;
    ast_heading(c,"System status");
    metric(c,"Uptime (s):       ",timer_ticks()/100u);
    if(pmm_get_stats(&mem)) {
        metric(c,"Managed RAM (KiB):",mem.managed_pages*(PMM_PAGE_SIZE/1024u));
        metric(c,"Free RAM (KiB):   ",mem.free_pages*(PMM_PAGE_SIZE/1024u));
    } else print_line(c,"Memory stats unavailable.");
    if(heap_get_stats(&heap)) metric(c,"Heap free (B):    ",heap.available);
    else print_line(c,"Heap stats unavailable.");
    if(nullfs_get_volume(&volume) && nullfs_free_count(&blocks)) {
        metric(c,"NullFS total KiB: ",(uint64_t)volume.blocks*(NULLFS_BLOCK_SIZE/1024u));
        metric(c,"NullFS free KiB:  ",(uint64_t)blocks*(NULLFS_BLOCK_SIZE/1024u));
    } else print_line(c,"NullFS stats unavailable.");
}

static void ast_drivers(struct vga_console *c,char *arg)
{
    if(!*arg || equal(arg,"list")) {
        ast_heading(c,"Built-in drivers");
        print_line(c,"vga       Text console");
        print_line(c,"keyboard  PS/2 keyboard");
#if AST_MOUSE
        print_line(c,"mouse     PS/2 pointing device");
#endif
        print_line(c,"pic       Interrupt controller");
        print_line(c,"pit       Interval timer");
        print_line(c,"rtc       CMOS clock");
        print_line(c,"ata       IDE disk");
        return;
    }
    if(!equal(arg,"status")) {ast_reference(c,"drivers");return;}
    ast_heading(c,"Device checks");
    struct rtc_time t;
    struct nullfs_volume volume;
    metric(c,"PIT ticks: ",timer_ticks());
    print_line(c,rtc_read(&t)?"RTC: readable":"RTC: read failed");
    print_line(c,nullfs_get_volume(&volume)?"NullFS: mounted":"NullFS: unavailable");
#if AST_MOUSE
    print_line(c,!mouse_available()?"PS/2 mouse: not detected":
                 mouse_has_wheel()?"PS/2 mouse: wheel mode":"PS/2 mouse: standard mode");
#endif
}

static void ast_pkg(struct vga_console *c,const struct shell_session *s,char *arg)
{
    if(!*arg || equal(arg,"help")) {ast_reference(c,"pkg");return;}
    char *name=split(arg);
    bool info=equal(arg,"info"),list=equal(arg,"list");
    if((info && (!*name || length(name)>NULLFS_NAME_MAX ||
        equal(name,".") || equal(name,".."))) ||
        (!info && (*name || (!list && !equal(arg,"status"))))) {
        ast_reference(c,"pkg");return;
    }
    for(unsigned i=0;name[i];i++)
        if(name[i]=='/' || space(name[i])) {ast_reference(c,"pkg");return;}
    char p[SHELL_PATH_CAPACITY]="/var/lib/packages";
    struct nullfs_entry d,r;
    if((s->uid && (!traverse(s,p)||!allowed_bits(s,p,5))) ||
        !nullfs_lookup(p,&d) || d.type!=NULLFS_DIRECTORY) {
        print_line(c,"ast pkg: database unavailable or not readable.");return;
    }
    if(info) {
        copy_string(p,"/var/lib/packages/");
        copy_string(p+18,name);
        if(private_file(p) || (s->uid && (!traverse(s,p)||!allowed_bits(s,p,4)))) {
            print_line(c,"ast pkg: record unavailable or not readable.");return;
        }
        char bytes[TEXT_MAX];
        uint32_t n;
        if(load_text(c,p,bytes,&n)) output_text(c,bytes,n);
        return;
    }
    unsigned count=0;
    for(unsigned i=0;i<NULLFS_ROOT_ENTRIES;i++) {
        int rc=nf_slot(d.first_block,i,&r);
        if(rc<0) {print_line(c,"ast pkg: directory read error.");return;}
        if(rc && r.type==NULLFS_FILE) {
            if(list) print_line(c,r.name);
            ++count;
        }
    }
    metric(c,"Local package records: ",count);
}

static void ast_config(struct vga_console *c,const struct shell_session *s,
                       struct system_config *cfg,char *arg)
{
    if(!cfg) {print_line(c,"ast config: configuration unavailable.");return;}
    char *value=split(arg);
    bool host=equal(arg,"hostname"),clock=equal(arg,"clock");
    if(*arg && !host && !clock) {ast_reference(c,"config");return;}
    if(!*value) {
        if(!*arg || host) {vga_write(c,"Hostname: ");print_line(c,cfg->hostname);}
        if(!*arg || clock) print_line(c,cfg->clock_24h?"Clock: 24-hour":"Clock: 12-hour");
        return;
    }
    if(s->uid) {print_line(c,"ast config: administrator required to change settings.");return;}
    struct system_config next=*cfg;
    if(host) {
        if(!config_valid_hostname(value)) {print_line(c,"ast config: invalid hostname.");return;}
        copy_string(next.hostname,value);
    } else if(clock && (equal(value,"12") || equal(value,"24"))) {
        next.clock_24h=equal(value,"24");
    } else {print_line(c,"Usage: ast config clock 12|24");return;}
    if(!config_save(&next)) {print_line(c,"ast config: save failed.");return;}
    *cfg=next;
    print_line(c,"Configuration saved.");
}

static void ast_run(struct vga_console *c,const struct shell_session *s,
                    struct system_config *cfg,char *arg)
{
    unsigned n=length(arg);
    while(n && space(arg[n-1])) arg[--n]=0;
    char *rest=split(arg);
    if(!*arg || equal(arg,"help") || equal(arg,"--help")) {ast_reference(c,rest);return;}
    if(equal(arg,"config")) {ast_config(c,s,cfg,rest);return;}
    if(equal(arg,"drivers")) {ast_drivers(c,rest);return;}
    if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
    if(*rest) {ast_reference(c,arg);return;}
    if(equal(arg,"version") || equal(arg,"--version")) {
        print_line(c,"AST 1.0  |  NullOS shell 6.14  |  x86_64");
    } else if(equal(arg,"info")) {
        ast_heading(c,"NullOS x86_64");
        if(cfg) {vga_write(c,"Host: ");print_line(c,cfg->hostname);}
        vga_write(c,"User: ");print_line(c,s->name);
        metric(c,"UID:  ",s->uid);
        vga_write(c,"Home: ");print_line(c,s->home);
        vga_write(c,"Group: ");print_line(c,s->group);
    } else if(equal(arg,"status")) ast_status(c);
    else if(equal(arg,"update")) {
        print_line(c,"ast update: network updater not installed.");
        print_line(c,"No update check performed. Nothing changed.");
    } else if(equal(arg,"astro")) {
        ast_heading(c,"Astro Linux");
        print_line(c,"Same three letters. Different kernel.");
    } else print_line(c,"ast: unknown command. Try ast help.");
}
'''

edit(cc,'#include "access.inc"','#include "access.inc"\n#include "ast.inc"')
anchor='    if (access_command(console,cwd,session,line,argument,cfg,input)) return true;'
srcpos=cc.read_text().find(anchor)
if srcpos>=0:
    first=cc.read_text().find("if (session->must_change)")
    if first<0 or first>srcpos:raise SystemExit("Missing login restriction. No changes.")
edit(cc,anchor,'''    if (equal(line,"ast")) {
        ast_run(console,session,cfg,argument);
        return true;
    }
    if (!*argument && (equal(line,"cat") || equal(line,"stat") ||
        equal(line,"mkdir") || equal(line,"touch"))) {
        vga_write(console,"Usage: ");
        if (session->uid && equal(line,"stat")) vga_write(console,"sudo ");
        vga_write(console,line);
        print_line(console,equal(line,"mkdir")?" DIRECTORY":" PATH");
        return true;
    }
'''+anchor)
edit(acl,'        print_line(c,"Allowed: id whoami ls cat stat df drivers mkdir touch");return true;',
'''        print_line(c,"Allowed with sudo: id whoami ls cat stat df drivers mkdir touch");
        print_line(c,"Example: sudo df");
        return true;''')
edit(acl,'    if (!ls&&!cd&&!cat&&!mkdir&&!touch&&!write&&!chmod&&!rm&&!rmdir) goto denied;',
'''    if (equal(cmd,"df") || equal(cmd,"stat") || equal(cmd,"drivers")) {
        vga_write(c,cmd);
        if (me->sudo_allowed) {
            vga_write(c,": run with sudo, e.g. sudo ");
            vga_write(c,cmd);
            print_line(c,equal(cmd,"stat")?" PATH":"");
        } else print_line(c,": administrator privileges required.");
        return;
    }
    if (!ls&&!cd&&!cat&&!mkdir&&!touch&&!write&&!chmod&&!rm&&!rmdir) {
        vga_write(c,cmd);
        print_line(c,": not available in this session. Try help.");
        return;
    }''')
edit(acl,'    if(!*arg && !cd && !ls) goto denied;',
'''    if(!*arg && !cd && !ls) {
        vga_write(c,"Usage: "); vga_write(c,cmd);
        print_line(c,write?" PATH TEXT":chmod?" MODE PATH":" PATH");
        return;
    }''')
edit(acl,'    if(!exists) goto denied;',
'''    if(!exists) {
        vga_write(c,cmd); print_line(c,": path not found or unreadable.");return;
    }
    if(mkdir || touch) {
        vga_write(c,cmd); print_line(c,": entry already exists.");return;
    }
    if(cat && e.type==NULLFS_DIRECTORY) {print_line(c,"cat: path is a directory.");return;}
    if(cd && e.type!=NULLFS_DIRECTORY) {print_line(c,"cd: not a directory.");return;}''')
edit(acl,'    print_line(c,"Access denied, unavailable path, or unsupported user command.");',
'''    vga_write(c,cmd);
    print_line(c,": access denied or filesystem operation failed.");''')
edit(acl,'        print_line(c,"Terminal: echo clear help");','''        print_line(c,"Terminal: echo clear help");
        print_line(c,"System: ast help | ast info | ast status | ast drivers");''')
if helpfile.exists():
    first=helpfile.read_text()
    import re
    marker=re.search(r'\{\s*"Files",\s*"ls",',first)
    if not marker: raise SystemExit("Unexpected help.c; no changes.")
    edit(helpfile,marker.group(),'''{"AST","ast","ast help [COMMAND]","Display the AST system command reference."},
    {"AST","ast","ast info | status | version","Display host information or live statistics."},
    {"AST","ast","ast drivers [list|status]","List built-ins and available checks."},
    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update","Report whether the updater is available."},
    '''+marker.group())
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    shutil.copytree("kernel",root/"kernel")
    for p,src in changes.items(): (root/p).write_text(src)
    for p in changes:
        if p.suffix==".c":
            subprocess.run(["gcc","-std=c11","-m64","-Os","-ffreestanding","-fno-pie",
                "-fno-stack-protector","-mno-red-zone","-mgeneral-regs-only",
                "-Wall","-Wextra","-Werror","-c",str(p),"-o","check.o"],cwd=root,check=True)
if "--check" in sys.argv:
    print("6.14 source and compile checks passed. No files changed.")
    sys.exit(0)
backup=Path(tempfile.mkdtemp(prefix="build-backup-6.14-",dir="."))
print("Backup:",backup)
for p in changes:
    if p!=ast:
        (backup/p).parent.mkdir(exist_ok=True,parents=True)
        shutil.copy2(p,backup/p)
try:
    for p,src in changes.items():
        p.write_text(src)
        print("Updated",p)
except BaseException:
    for p in changes:
        if p!=ast: shutil.copy2(backup/p,p)
        else: p.unlink(missing_ok=True)
    raise

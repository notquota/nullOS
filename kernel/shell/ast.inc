/* NullOS 6.14. The AST prefix is not an elevation mechanism.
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
    {"pci","pci","List PCI hardware devices."},
    {"wifi","wifi [status|selftest|firmware|mmio|dma|test|host]","Identify possible PCI wireless devices."},

    {"net","net [status|up|down|renew|test|reconnect|speed|stats|mmio|internet]","ip addr | ip route | ifconfig | arp -a | ping HOST"},
    {"internet","net internet","HTTP HEAD example.com | nslookup HOST | http HOST"},
    {"help", "help [COMMAND]", "List commands or show one topic."},
    {"version", "version", "Show this shell's AST release."},
    {"info", "info", "Show the host, architecture, user and home."},
    {"status", "status", "Show uptime, memory and NullFS space."},
    {"drivers", "drivers [list|status]", "List built-ins or check available devices."},
    {"pkg", "pkg list|status|info NAME|search [NAME]|install NAME", "Read records or install signed data."},
    {"config", "config [hostname|clock] [VALUE]", "View settings. Only root can change them."},
    {"install","install NAME","Install signed data; NPKG files go into /apps/NAME."},
    {"verify","verify NAME","Verify a local NPKG against its signed catalog."},
    {"remove","remove NAME","Remove an unmodified NPKG and its receipt."},
    {"boot","boot [status|stage]","List VDI slots or retry a kernel update."},
    {"update","update [--check|--plan|--index|--history|--rollback|--helper]","HTTPS by default. Rollback verifies a manual one-boot fallback."},
    {"deps","deps NAME","List repository revision and direct requirements."},
    {"installed","installed NAME","Read installed revision and requirements offline."},
    {"upgrade","upgrade [NAME]","Upgrade named package or show system ISO staging details."},
    {"get","get NAME","Verify and cache a signed data package."},
    {"https","https","Verify direct HTTPS and signed index."},
    {"sockets","net sockets | net parallel","Show active clients or test three at once."}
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
        print_line(c,"pci       PCI bus");
        print_line(c,"e1000     Intel 82540EM (polling)");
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

#include "net.inc"
#include "repo.inc"
#include "update10.inc"
static void ast_run(struct vga_console *c,const struct shell_session *s,
                    struct system_config *cfg,char *arg,const char *cwd)
{
    unsigned n=length(arg);
    while(n && space(arg[n-1])) arg[--n]=0;
    char *rest=split(arg);
    copy_string(cwd85,cwd);
    if(equal(arg,"deps") || equal(arg,"installed") || (equal(arg,"upgrade") && *rest)){
        if(s->uid){print_line(c,"Root required.");return;}
        if(!nname(rest)){print_line(c,"Expected a package name.");return;}
        extra85(c,arg,rest,cwd);return;
    }
    if(equal(arg,"install") || equal(arg,"verify") || equal(arg,"remove")){
        if(s->uid){print_line(c,"Root required.");return;}
        if(!nname(rest)){print_line(c,"Expected a package name.");return;}
        if(equal(arg,"install")) package713(c,rest,true,false,false);
        else nlocal(c,rest,equal(arg,"remove"),cwd);
        return;
    }
#ifndef NULLOS_77_TEST
    if(equal(arg,"net") && equal(rest,"speed")){
        if(speed12())metric(c,"Last HTTPS transfer, bytes/s (includes handshake): ",speed12());
        else print_line(c,"No sample. Run ast https.");
        return;
    }
    if(equal(arg,"boot")){
        if(s->uid){print_line(c,"Root required.");return;}
        ast_boot11(c,rest);return;
    }
#endif
    if(equal(arg,"update")){
        if(s->uid){print_line(c,"Root required.");return;}
        if(equal(rest,"--index")){unsigned n;(void)catalog713(c,&n,true);return;}
        if(equal(rest,"--check")){update10(c,cwd,true,true);return;}
#ifndef NULLOS_77_TEST
        if(equal(rest,"--history")){history12(c,0,0);ast_boot11(c,"status");return;}
        if(equal(rest,"--rollback")){rollback12(c);return;}
        if(equal(rest,"--helper")){
            print_line(c,"Using legacy relay for this update only.");
            helper12=true;update10(c,cwd,false,false);helper12=false;return;
        }
#endif
        if(*rest && !equal(rest,"--plan")){ast_reference(c,"update");return;}
        update10(c,cwd,*rest!=0,false);return;
    }
    if(repo713(c,s->uid,arg,rest)) return;
    if(!*arg || equal(arg,"help") || equal(arg,"--help")) {ast_reference(c,rest);return;}
    if(equal(arg,"pci") || equal(arg,"wifi") || equal(arg,"net")) {
        net_cmd(c,s->uid,arg,rest);
        return;
    }
    if(equal(arg,"config")) {ast_config(c,s,cfg,rest);return;}
    if(equal(arg,"drivers")) {ast_drivers(c,rest);return;}
    if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
    if(*rest) {ast_reference(c,arg);return;}
    if(equal(arg,"version") || equal(arg,"--version")) {
        print_line(c,"AST 3.0  |  NullOS 14.1  |  net 12  |  x86_64");
#if defined(NULLOS_BUILD_SERIAL) && NULLOS_BUILD_SERIAL
        metric(c,"Kernel build: 14.1  |  release serial: ",NULLOS_BUILD_SERIAL);
#endif
    } else if(equal(arg,"info")) {
        ast_heading(c,"NullOS x86_64");
        if(cfg) {vga_write(c,"Host: ");print_line(c,cfg->hostname);}
        vga_write(c,"User: ");print_line(c,s->name);
        metric(c,"UID:  ",s->uid);
        vga_write(c,"Home: ");print_line(c,s->home);
        vga_write(c,"Group: ");print_line(c,s->group);
    } else if(equal(arg,"status")) ast_status(c);
    else if(equal(arg,"astro")) {
        ast_heading(c,"Astro Linux");
        print_line(c,"Same three letters. Different kernel.");
    } else print_line(c,"ast: unknown command. Try ast help.");
}

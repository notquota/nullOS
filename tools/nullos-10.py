#!/usr/bin/env python3
"""NullOS 10.0: live AST update, for an installed Chapter 9.8 tree.
Run at the project root. --check stages and tests, no option installs,
--test tests installed sources, --undo build-backup-10-... restores.
Does not publish releases, push Git commits, replace signing keys or edit VM media.
"""
import sys,shutil,subprocess,tempfile,json,hashlib
from pathlib import Path
def stop(msg): raise SystemExit(msg)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def test(root):
    for script in ("tools/build-10.sh","tools/release-10.sh"):
        subprocess.run(["bash","-n",script],cwd=root,check=True)
    subprocess.run([sys.executable,"-B","tools/test-10.py"],cwd=root,timeout=240,check=True)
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
def main(argv):
    root=Path.cwd()
    if not (root/'kernel/shell/host9.inc').is_file() or not (root/'userspace/user.ld').is_file():
        stop("Run from your working NullOS 9.8 source directory.")
    files=list(map(Path,[*PATCH,*ADDED]))
    for p in files:
        if p.resolve()!=root/p or p.is_symlink():stop('Unexpected link: '+str(p))
    if argv==['--test']:
        if any(not p.is_file() for p in files):stop('10.0 sources missing. Use --check first.')
        return test(root)
    if len(argv)==2 and argv[0]=='--undo':
        b=Path(argv[1]).resolve()
        if b.parent!=root or not b.name.startswith("build-backup-10-"):stop('Use the exact backup folder.')
        old,new=json.loads((b/'manifest.json').read_text())
        for p in files:
            if sha(p)!=new[str(p)] or sha(b/p)!=old[str(p)]:stop("Edited since install or damaged backup: "+str(p))
        restore(b);print('9.8 sources restored, no VM files changed.');return
    if argv and argv!=['--check']:stop('Use --check, --test, --undo BACKUP or no options.')
    before={str(p):sha(p) for p in files}
    out=transform()

    with tempfile.TemporaryDirectory(prefix="nullos10-stage-") as td:
        stage=Path(td)
        for name in ['kernel','userspace']:shutil.copytree(name,stage/name,symlinks=True)
        (stage/'tools').mkdir()
        for name in ['tools/npkg.py','tools/repo713.py','tools/publish9.py','tools/relay9.inc','tools/format-nullfs.py']:
            shutil.copyfile(name,stage/name)
        for p,src in out.items():
            if (stage/p).resolve()!=stage/p:stop("Unexpected staged link.")
            (stage/p).parent.mkdir(parents=True,exist_ok=True)
            (stage/p).write_text(src)
        test(stage)
        if argv:print('Preflight passed. No changes.');return
        if any(before[str(p)]!=sha(p) for p in files):stop('Sources changed while testing. Retry.')
        b=Path(tempfile.mkdtemp(prefix="build-backup-10-",dir="."))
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
        print('Installed the NullOS 10.0 updater. See tools/CHAPTER-10.md.')
        print('Undo sources: python3 tools/nullos-10.py --undo',b.name)

PATCH={
'kernel/drivers/vga.c':[
(r'''    for(unsigned i=0;i<WIDTH*HEIGHT;i++) VIDEO[i]=pixels[i];
    struct vga_console loc=*c;
    loc.row=y;loc.column=x;
    update_cursor(&loc);
}
''',r'''    for(unsigned i=0;i<WIDTH*HEIGHT;i++) VIDEO[i]=pixels[i];
    struct vga_console loc=*c;
    loc.row=y;loc.column=x;
    update_cursor(&loc);
}

/* Replace two reserved rows in the live view and scrollback without
 * advancing the cursor or reprinting previous percentages. */
void vga_progress10(struct vga_console *c,const char *first,const char *second)
{
    if(!c || !c->row || c->row>=HEIGHT) return;
    vga_live(c);
    for(unsigned i=0;i<2;i++){
        unsigned y=c->row+i-1;
        uint16_t *row=row_at(used-HEIGHT+y);
        const char *s=i?second:first;
        for(unsigned x=0;x<WIDTH;x++){
            uint16_t value=cell(c,*s?*s++:' ');
            if(value!=row[x]) VIDEO[y*WIDTH+x]=row[x]=value;
        }
    }
}
'''),
],
'kernel/drivers/vga.h':[
(r'''void vga_scroll(
    struct vga_console *console,
    int lines
);

void vga_live(struct vga_console *console);

void vga_backspace(
    struct vga_console *console
);
''',r'''void vga_scroll(
    struct vga_console *console,
    int lines
);

void vga_progress10(struct vga_console *,const char *,const char *);
void vga_live(struct vga_console *console);

void vga_backspace(
    struct vga_console *console
);
'''),
],
'kernel/shell/shell.c':[
(r'''                "Configuration unavailable; using defaults."
            );
        }

        copy_string(cwd, session.home);

        for (;;) {
            vga_set_color(
                console,
                VGA_LIGHT_CYAN,
''',r'''                "Configuration unavailable; using defaults."
            );
        }

        copy_string(cwd, session.home);
        if(!session.uid && !session.must_change){
            ast_login10(console);
            activity=timer_ticks();
        }

        for (;;) {
            vga_set_color(
                console,
                VGA_LIGHT_CYAN,
'''),
],
'kernel/shell/ast.inc':[
(r'''    {"pkg", "pkg list|status|info NAME|search [NAME]|install NAME", "Read records or install signed data."},
    {"config", "config [hostname|clock] [VALUE]", "View settings. Only root can change them."},
    {"install","install NAME","Install signed data; NPKG files go into /apps/NAME."},
    {"verify","verify NAME","Verify a local NPKG against its signed catalog."},
    {"remove","remove NAME","Remove an unmodified NPKG and its receipt."},
    {"update","update","Sync signed package catalog."},
    {"deps","deps NAME","List repository revision and direct requirements."},
    {"installed","installed NAME","Read installed revision and requirements offline."},
    {"upgrade","upgrade [NAME]","Upgrade named package or show system ISO staging details."},
    {"get","get NAME","Verify and cache a signed data package."},
    {"https","https","Test TLS via the host relay."},
''',r'''    {"pkg", "pkg list|status|info NAME|search [NAME]|install NAME", "Read records or install signed data."},
    {"config", "config [hostname|clock] [VALUE]", "View settings. Only root can change them."},
    {"install","install NAME","Install signed data; NPKG files go into /apps/NAME."},
    {"verify","verify NAME","Verify a local NPKG against its signed catalog."},
    {"remove","remove NAME","Remove an unmodified NPKG and its receipt."},
    {"update","update [--plan | --index]","Preview, sync only, or apply signed updates."},
    {"deps","deps NAME","List repository revision and direct requirements."},
    {"installed","installed NAME","Read installed revision and requirements offline."},
    {"upgrade","upgrade [NAME]","Upgrade named package or show system ISO staging details."},
    {"get","get NAME","Verify and cache a signed data package."},
    {"https","https","Test TLS via the host relay."},
'''),
(r'''    print_line(c,"Configuration saved.");
}

#include "net.inc"
#include "repo.inc"
static void ast_run(struct vga_console *c,const struct shell_session *s,
                    struct system_config *cfg,char *arg,const char *cwd)
{
    unsigned n=length(arg);
    while(n && space(arg[n-1])) arg[--n]=0;
''',r'''    print_line(c,"Configuration saved.");
}

#include "net.inc"
#include "repo.inc"
#include "update10.inc"
static void ast_run(struct vga_console *c,const struct shell_session *s,
                    struct system_config *cfg,char *arg,const char *cwd)
{
    unsigned n=length(arg);
    while(n && space(arg[n-1])) arg[--n]=0;
'''),
(r'''        if(!nname(rest)){print_line(c,"Expected a package name.");return;}
        if(equal(arg,"install")) package713(c,rest,true,false,false);
        else nlocal(c,rest,equal(arg,"remove"),cwd);
        return;
    }
    if(repo713(c,s->uid,arg,rest)) return;
    if(!*arg || equal(arg,"help") || equal(arg,"--help")) {ast_reference(c,rest);return;}
    if(equal(arg,"pci") || equal(arg,"wifi") || equal(arg,"net")) {
        net_cmd(c,s->uid,arg,rest);
        return;
''',r'''        if(!nname(rest)){print_line(c,"Expected a package name.");return;}
        if(equal(arg,"install")) package713(c,rest,true,false,false);
        else nlocal(c,rest,equal(arg,"remove"),cwd);
        return;
    }
    if(equal(arg,"update")){
        if(s->uid){print_line(c,"Root required.");return;}
        if(equal(rest,"--index")){unsigned n;(void)catalog713(c,&n,true);return;}
        if(*rest && !equal(rest,"--plan")){print_line(c,"Usage: ast update [--plan | --index]");return;}
        update10(c,cwd,*rest!=0,false);return;
    }
    if(repo713(c,s->uid,arg,rest)) return;
    if(!*arg || equal(arg,"help") || equal(arg,"--help")) {ast_reference(c,rest);return;}
    if(equal(arg,"pci") || equal(arg,"wifi") || equal(arg,"net")) {
        net_cmd(c,s->uid,arg,rest);
        return;
'''),
(r'''    if(equal(arg,"config")) {ast_config(c,s,cfg,rest);return;}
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
''',r'''    if(equal(arg,"config")) {ast_config(c,s,cfg,rest);return;}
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
'''),
],
'kernel/shell/help.c':[
(r'''    {"AST","ast","ast help [COMMAND]","Display the AST system command reference."},
    {"AST","ast","ast info | status | version","Display host information or live statistics."},
    {"AST","ast","ast drivers [list|status]","List built-ins and available checks."},
    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update","Refresh the signed repository catalog."},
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
    {"AST","ast","ast update [--plan | --index]","Update apps and stage a changed ISO on the host."},
    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Processes","lx","lx APP --out /root/NEW","Save a new file after successful exit."},
    {"Processes","lx","lx APP --tty","Allow terminal input and ANSI colors for 30s."},
    {"Tools","git","git help","Git release history and local blob hashes."},
'''),
],
'kernel/shell/commands.h':[
(r'''#define LOGIN_IDLE_TICKS (15ull*60ull*100ull)
bool login_check(struct shell_session *, const char *, const char *);
bool auth_event(const char *,unsigned,unsigned);
bool switch_session(struct vga_console *,struct shell_session *,char *,const char *,shell_input_fn);

bool commands_execute(
    struct vga_console *console,
    char cwd[SHELL_PATH_CAPACITY],
    char *line,
    const struct shell_session *session,
''',r'''#define LOGIN_IDLE_TICKS (15ull*60ull*100ull)
bool login_check(struct shell_session *, const char *, const char *);
bool auth_event(const char *,unsigned,unsigned);
bool switch_session(struct vga_console *,struct shell_session *,char *,const char *,shell_input_fn);

void ast_login10(struct vga_console *);
bool commands_execute(
    struct vga_console *console,
    char cwd[SHELL_PATH_CAPACITY],
    char *line,
    const struct shell_session *session,
'''),
],
'kernel/shell/lifecycle.inc':[
(r'''    Node85 nodes[MAX85];
    unsigned order[MAX85],count,used,indexlen;
    uint8_t buf[GROUP85],catalog[CAT_MAX];
    struct vga_console *c;
    const char *cwd;
} tx85 __attribute__((section(".data")))={0};

static bool bad85(const char *s){return fail713(tx85.c,s);}
static void str85(char *out,unsigned x)
{
''',r'''    Node85 nodes[MAX85];
    unsigned order[MAX85],count,used,indexlen;
    uint8_t buf[GROUP85],catalog[CAT_MAX];
    struct vga_console *c;
    const char *cwd;
    bool (*progress)(unsigned);
} tx85 __attribute__((section(".data")))={0};

static bool bad85(const char *s){return fail713(tx85.c,s);}
static void str85(char *out,unsigned x)
{
'''),
(r'''        unsigned n;
        if(!fetch713(tx85.c,request,GROUP85+1,&n,false) ||
           !unpack85(bytes713+4,n,want) ||
           !hash85(tx85.buf,want,r->node->manifest+f->hash+part*32))
            return bad85("Invalid or incomplete package block.");
        r->last=part;
    }
    for(unsigned j=0;j<count;j++) out[j]=tx85.buf[at+j];
    return true;
}
''',r'''        unsigned n;
        if(!fetch713(tx85.c,request,GROUP85+1,&n,false) ||
           !unpack85(bytes713+4,n,want) ||
           !hash85(tx85.buf,want,r->node->manifest+f->hash+part*32))
            return bad85("Invalid or incomplete package block.");
        if(tx85.progress && !tx85.progress(want)) return false;
        r->last=part;
    }
    for(unsigned j=0;j<count;j++) out[j]=tx85.buf[at+j];
    return true;
}
'''),
(r'''}
static bool stage85(Node85 *x)
{
    Info85 *v=&x->now;
    char dir[48],rec[68],p[104];paths85(v->name,1,dir,rec);
    vga_write(tx85.c,"Staging ");vga_write(tx85.c,v->name);metric(tx85.c,"  bytes: ",v->total);
    if(!nullfs_create_entry(dir,NULLFS_DIRECTORY,0)) return false;
    x->staged=true;
    path85(p,dir,".catalog");
    if(!ncreate(p,index713,tx85.indexlen)) return false;
    path85(p,dir,".npkg");
''',r'''}
static bool stage85(Node85 *x)
{
    Info85 *v=&x->now;
    char dir[48],rec[68],p[104];paths85(v->name,1,dir,rec);
    if(!tx85.progress){vga_write(tx85.c,"Staging ");vga_write(tx85.c,v->name);metric(tx85.c,"  bytes: ",v->total);}
    if(!nullfs_create_entry(dir,NULLFS_DIRECTORY,0)) return false;
    x->staged=true;
    path85(p,dir,".catalog");
    if(!ncreate(p,index713,tx85.indexlen)) return false;
    path85(p,dir,".npkg");
'''),
],
}
ADDED={
'kernel/shell/update10.inc':r'''/* Single-shell updater. All signatures, package conflicts, dependencies and
 * removals are checked before live package paths are touched. */
static struct {
    unsigned serial,total,received,pct,iso,files;
    char source[161],mode;
    bool refresh,lines,login;
    Info85 verify;
} up10 __attribute__((section(".data")))={0};

static void tag10(struct vga_console *c,bool ok,const char *msg)
{
    uint8_t saved=c->color;
    c->color=(saved&0xf0)|(ok?VGA_LIGHT_GREEN:VGA_LIGHT_RED);
    vga_write(c,ok?"[  OK  ] ":"[FAILED] ");c->color=saved;print_line(c,msg);
}
static bool rpc10(const char *op,uint8_t *code)
{
    char q[40]="U ";unsigned n;
    append85(q,op);
    if(equal(op,"CHECK")||equal(op,"ISO")){
        append85(q," ");str85(q+length(q),up10.serial);
    }
    append85(q,"\n");
    if(!fetch713(tx85.c,q,1,&n,false) || n!=1) return false;
    *code=bytes713[4];return true;
}
#define TEMP10 "/var/lib/.ast-next"
#define BACK10 "/var/lib/.ast-last"
static bool connect10(void)
{
    struct vga_console *c=tx85.c;
    if(exists85(TEMP10) || exists85(BACK10))
        return bad85("Index recovery needed: inspect /var/lib/.ast-next and .ast-last.");
    unsigned n;uint8_t code;
    if(!fetch713(c,"U SOURCE\n",160,&n,false)) return bad85("Start the Chapter 10 release helper.");
    for(unsigned i=0;i<n;i++){
        uint8_t ch=bytes713[4+i];
        up10.source[i]=ch>=32 && ch<=126 && ch!=39?(char)ch:'?';
    }
    up10.source[n]=0;
    vga_write(c,up10.login?"Checking Git tools: ":"Checking release: ");print_line(c,up10.source);
    if(!rpc10("START",&code)) return false;
    for(unsigned i=0;code=='W';i++){
        if(i>=(up10.login?15u:600u)) return bad85("Refresh pending. Retry ast update later.");
#ifndef NULLOS_77_TEST
        uint64_t start=timer_ticks();
        while(timer_ticks()-start<10){net_poll();__asm__ volatile("hlt" ::: "memory");}
#endif
        if(!rpc10("STATE",&code)) return false;
    }
    if(code!='R') return bad85("Fetch failed. Keeping the previous release.");
    if(!fetch713(c,"INDEX\n",CAT_MAX,&n,false)) return false;
    const uint8_t *p=bytes713+4;
    if(!catalog_ok(p,n)) return bad85("Catalog signature rejected.");
    up10.serial=be713(p+4);
    if(exists85(INDEX713)){
        uint32_t old;
        if(!nullfs_read_file(INDEX713,index713,CAT_MAX,&old) || !catalog_ok(index713,old))
            return bad85("Local catalog is damaged.");
        unsigned v=be713(index713+4);
        if(up10.serial<v || (v==up10.serial && (n!=old || !crypto_equal(index713,p,n))))
            return bad85("Older or conflicting catalog rejected.");
        up10.refresh=up10.serial>v;
    }else up10.refresh=true;
    tx85.indexlen=n;
    for(unsigned j=0;j<n;j++) index713[j]=p[j];
    return true;
}
static bool has10(const Info85 *v,const char *leaf)
{
    for(unsigned i=0;i<v->nf;i++) if(equal(v->files[i].name,leaf)) return true;
    return false;
}
static bool plan10(void)
{
    struct vga_console *c=tx85.c;
    unsigned other=0;
    if(up10.login){
        if(!row85(index713,tx85.indexlen,"gitmini")) return bad85("No gitmini package in this catalog.");
        if(!solve85("gitmini",1,0,0)) return false;
    }else{
        for(unsigned at=8;at<tx85.indexlen-256;at+=64){
            const uint8_t *r=index713+at;
            const char *name=(const char *)r;
            if(equal(name,"system")) continue;
            bool seen=false;
            for(unsigned i=0;i<tx85.count;i++) if(equal(name,tx85.nodes[i].now.name)) seen=true;
            if(seen) continue;
            unsigned size;
            if(!fetchDoc85(r,&size)) return bad85("Manifest download or hash check failed.");
            if(!is285(bytes713+4,size)){other++;continue;}
            if(!solve85(name,1,bytes713+4,size)) return false;
        }
    }
    unsigned needed=up10.refresh?1:0;
    for(unsigned i=0;i<tx85.used;i++){
        Node85 *x=&tx85.nodes[tx85.order[i]];
        for(unsigned j=0;j<x->old.nf;j++){
            if(has10(&x->now,x->old.files[j].name)) continue;
            vga_write(c,"Refusing removal: /apps/");vga_write(c,x->now.name);
            vga_putc(c,'/');print_line(c,x->old.files[j].name);
            return false;
        }
        up10.total+=x->now.total;
        up10.files+=x->now.nf;
        needed+=3+(x->len+4091)/4092;
        for(unsigned j=0;j<x->now.nf;j++) needed+=(x->now.files[j].size+4091)/4092;
    }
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
            const char *leaf=x->now.files[j].name;
            path85(path,d,leaf);
            vga_write(c,has10(&x->old,leaf)?"  UPDATE  ":"  ADD     ");print_line(c,path);
        }
        path85(path,d,".npkg");vga_write(c,"  META    ");print_line(c,path);
        path85(path,d,".catalog");vga_write(c,"  META    ");print_line(c,path);
        vga_write(c,"  META    ");print_line(c,r);
    }
    if(up10.refresh) print_line(c,"  INDEX   " INDEX713);
    if(up10.mode=='P') print_line(c,"  STAGE   system.bin -> NullOS-staged/ (host ISO)");
    return true;
}
static void draw10(void)
{
    char pull[96]="Pulling update from '",image[80]="";
    unsigned n=length(up10.source);
    if(n<=42) append85(pull,up10.source);
    else{
        unsigned start=length(pull);
        for(unsigned i=0;i<22;i++) pull[start+i]=up10.source[i];
        pull[start+22]=0;append85(pull,"...");append85(pull,up10.source+n-17);
    }
    append85(pull,"'  ");
    if(up10.total){
        str85(pull+length(pull),up10.pct);append85(pull,"%");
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
{
    if(up10.lines){vga_putc(tx85.c,'\n');up10.lines=false;}
}
static bool advance10(unsigned bytes)
{
    unsigned last=up10.pct,old=up10.iso;
    if(bytes>up10.total-up10.received) return false;
    up10.received+=bytes;
    if(up10.total) up10.pct=(unsigned)((uint64_t)up10.received*100/up10.total);
    if(up10.mode=='P' && up10.iso<100){
        uint8_t p;
        if(!rpc10("ISO",&p) || p>100 || p<old) return false;
        up10.iso=p;
    }
    if(up10.pct!=last || up10.iso!=old) draw10();
    return true;
}
/* Publish a checked index only after all package readbacks succeed.
 * Reserve distinct temporary names, never overwrite an unknown backup. */
static bool publish10(unsigned n)
{
    if(!up10.refresh) return true;
    bool old=exists85(INDEX713);
    if(exists85(TEMP10) || exists85(BACK10) || !ncreate(TEMP10,index713,n)) return false;
    if(old && !nf_move(INDEX713,BACK10)){
        (void)nullfs_unlink(TEMP10);return false;
    }
    if(!nf_move(TEMP10,INDEX713)){
        if(old) (void)nf_move(BACK10,INDEX713);
        (void)nullfs_unlink(TEMP10);return false;
    }
    if(!nsame(INDEX713,index713,n)){
        if(nf_move(INDEX713,TEMP10)){
            if(old) (void)nf_move(BACK10,INDEX713);
            (void)nullfs_unlink(TEMP10);
        }
        return false;
    }
    if(old && !nullfs_unlink(BACK10)) print_line(tx85.c,"[ WARN ] Previous index backup left in /var/lib.");
    return true;
}
static bool apply10(void)
{
    struct vga_console *c=tx85.c;
    if(!tx85.used && !up10.refresh && up10.mode!='P'){
        tag10(c,true,up10.login?"Git tools verified and current.":"Signed catalog and packages already current.");
        return true;
    }
    vga_putc(c,'\n');up10.lines=true;draw10();
    tx85.progress=advance10;
    for(unsigned i=0;i<tx85.used;i++)
        if(!stage85(&tx85.nodes[tx85.order[i]])) goto abort;
    if(up10.received!=up10.total) goto abort;
    for(unsigned i=0;up10.mode=='P' && up10.iso<100;i++)
        if(i>=520 || !advance10(0)) goto abort;
    finish10();
    unsigned n;
    if(!fetch713(c,"INDEX\n",CAT_MAX,&n,false) || n!=tx85.indexlen ||
       !crypto_equal(bytes713+4,index713,n)){bad85("Release changed. Retry.");goto abort;}
    for(unsigned i=0;i<tx85.used;i++)
        if(!swap85(&tx85.nodes[tx85.order[i]],false)) goto abort;
    for(unsigned i=0;i<tx85.used;i++){
        Node85 *x=&tx85.nodes[tx85.order[i]];
        if(!local85(x->now.name,&up10.verify,true) || up10.verify.version!=x->now.version) goto abort;
    }
    if(!publish10(n)){
        bad85("Catalog write/readback failed; inspect index.");goto abort;
    }
    bool clean=true;
    for(unsigned i=0;i<tx85.used;i++){
        Node85 *x=&tx85.nodes[tx85.order[i]];
        if(x->installed){
            char dir[48],r[68];paths85(x->now.name,2,dir,r);
            if(!clear85(&x->old,2) || !nullfs_unlink(r)) clean=false;
        }
    }
    tag10(c,true,"Signed catalog verified.");
    for(unsigned i=0;i<tx85.used;i++){
        Node85 *x=&tx85.nodes[tx85.order[i]];
        char msg[80]="";copy_string(msg,x->installed?"Updated ":"Installed ");
        append85(msg,x->now.name);append85(msg," v");str85(msg+length(msg),x->now.version);
        tag10(c,true,msg);
    }
    if(up10.mode=='P') tag10(c,true,"ISO verified and staged on host. Running image unchanged.");
    if(up10.mode=='S') tag10(c,true,"Host ISO already staged.");
    if(up10.mode=='C') tag10(c,true,"Host ISO unchanged.");
    if(!clean) print_line(c,"[ WARN ] Update live. Previous staging files need cleanup.");
    metric(c,"Application files written: ",up10.files);
    return true;
abort:
    finish10();
    if(up10.mode=='P'){
        if(up10.iso!=100){uint8_t code;(void)rpc10("CANCEL",&code);}
        else print_line(c,"[ WARN ] The verified host ISO remains staged; it was not activated.");
    }
    return undo85();
}
static void update10(struct vga_console *c,const char *cwd,bool preview,bool login)
{
    crypto_wipe(&tx85,sizeof tx85);tx85.c=c;tx85.cwd=cwd;
    crypto_wipe(&up10,sizeof up10);up10.login=login;
    bool ok=connect10() && plan10() && (preview || apply10());
    finish10();tx85.progress=0;
    if(!ok) tag10(c,false,login?"Git refresh unavailable. Login continues.":"Update stopped. Check messages above.");
    else if(preview) print_line(c,"Preview only. No packages or ISO written.");
}
void ast_login10(struct vga_console *c)
{
    if(!net4.up || !net4.lease.ip){
        print_line(c,"Git check deferred: offline. Use ast update when connected.");return;
    }
    update10(c,"/root",false,true);
}
''',
'tools/branch10.py':r'''#!/usr/bin/env python3
"""Verify a local release. Only --push publishes the verified release tree.
Does not use the developer index, switch branches or force a ref."""
from pathlib import Path
import argparse,runpy,subprocess as sp,tempfile
import repo713 as repo
from publish10 import extend

BRANCH='refs/heads/nullos-releases'
URL='https://github.com/notquota/nullOS.git'

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("bundle",type=Path)
    p.add_argument("--push",action="store_true",help="publish to the public nullos-releases branch")
    a=p.parse_args()
    bundle=a.bundle.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='nullos-branch-') as work:
        root=Path(work)
        def git(*args,timeout=150):
            return sp.check_output(['git','--no-pager','-c','fetch.fsckObjects=true',*args],cwd=root,timeout=timeout)
        git('init','--bare','--quiet','--template=')
        git('fetch','--quiet','--no-tags','--no-recurse-submodules','--',str(bundle),'refs/heads/main')
        commit=git('rev-parse','FETCH_HEAD^{commit}').strip().decode()
        tree=git('rev-parse',commit+'^{tree}').strip().decode()
        paths={}
        for row in git('ls-tree','-z',tree).split(b'\0'):
            if not row:continue
            meta,leaf=row.split(b'\t',1)
            repo.require(meta.startswith(b'100644 blob ') or meta.startswith(b'100755 blob '),'only regular files')
            paths[leaf.decode('ascii')]=meta.split()[2].decode()
        def read(leaf,cap):
            oid=paths.pop(leaf)
            repo.require(int(git('cat-file','-s',oid))<=cap,'artifact too large')
            return git('cat-file','blob',oid)
        check=root/'check.py'
        check.write_text(extend(Path(repo.__file__).read_text()))
        h=runpy.run_path(str(check))
        serial,rows=h['checkpackages9'](read,read('index.bin',1288))
        _,size,digest=rows['system'];image=read('system.bin',size)
        repo.require(len(image)==size and image[32769:32774]==b'CD001' and repo.sha(image)==digest,'bad system image')
        repo.require(not paths,'unexpected extra files')
        print('Verified release',serial,'for',URL,BRANCH)
        print('Catalog:',', '.join(rows),'| ISO bytes:',size)
        if not a.push:
            print('Local verification only. Nothing published.');return
        refs=git('ls-remote','--refs',URL,BRANCH).splitlines()
        parent=[]
        if refs:
            git('fetch','--quiet','--no-tags','--',URL,BRANCH)
            prev=git('rev-parse','FETCH_HEAD^{commit}').strip().decode()
            prior=git('cat-file','blob',prev+':index.bin')
            old,_=repo.parse(prior)
            repo.require(serial>old,'use a higher catalog serial')
            parent=['-p',prev]
        tip=git('-c','user.name=NullOS','-c','user.email=release@nullos.invalid',
                'commit-tree',tree,*parent,'-m',f'NullOS signed release {serial}').strip().decode()
        sp.run(['git','push',URL,tip+':'+BRANCH],check=True,cwd=root,timeout=180)
if __name__=='__main__':main()
''',
'tools/build-10.sh':r'''#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
serial=${1:?usage: bash tools/build-10.sh NEW_SERIAL [extra.npkg ...]}
shift
if ! [[ $serial =~ ^[1-9][0-9]{0,9}$ ]] || ((serial<2 || serial>4294967295)); then
    echo "Invalid release serial" >&2; exit 1
fi
test -f "$HOME/.config/nullos/release713.pem" || {
    echo "Missing your existing 7.13 signing key. Do not replace it." >&2; exit 1; }
out=build-10-$serial
mkdir "$out"
bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
bash tools/build.sh "$out" 1024
bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-10.0.iso"
python3 tools/publish10.py "$serial" "$out/NullOS-10.0.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$@"
''',
'tools/model10.c':r'''#define NULLOS_77_TEST 1
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "kernel/shell/commands.c"
#include "kernel/drivers/ata.h"
#include "kernel/fs/rootfs.h"
static FILE *disk;
uint32_t ata_sector_count(void){return 96*2048;}
bool ata_read_sector(uint32_t lba,void *out){
    assert(lba>=ATA_FS_START && lba<ata_sector_count());
    return !fseek(disk,lba*512L,SEEK_SET) && fread(out,512,1,disk)==1;
}
bool ata_write_sector(uint32_t lba,const void *in){
    assert(lba>=ATA_FS_START && lba<ata_sector_count());
    return !fseek(disk,lba*512L,SEEK_SET) && fwrite(in,512,1,disk)==1;
}
bool rtc_read(struct rtc_time *t){(void)t;return false;}
static char log713[32768];
static unsigned pos;
void vga_putc(struct vga_console *c,char x){
    (void)c;assert(pos<32767);log713[pos++]=x;log713[pos]=0;
}
void vga_write(struct vga_console *c,const char *text){while(*text)vga_putc(c,*text++);}
static unsigned busy,count713,broken;
unsigned socket_count(void){return busy;}
void socket_pump(void){}
void socket_close(unsigned slot){assert(!slot);busy=0;}
bool socket_done(unsigned slot,unsigned *n,const char **err){
    assert(!slot);*n=count713;*err=0;return true;
}
const char *socket_start(unsigned slot,IP ip,uint16_t port,const uint8_t *q,
                         unsigned n,uint8_t *out,unsigned cap){
    assert(!busy && !slot && ip==HOST713 && port==PORT713);
    extern unsigned current,raw85,rle85;
    assert(n && n<60 && q[n-1]=='\n');
    busy=1;
    char path[96],which[64]={0};
    memcpy(which,q,n-1);
    if(!strncmp(which,"U ISO ",6)){
        static unsigned calls;
        out[0]=out[1]=out[2]=0;out[3]=1;
        out[4]=(unsigned char)(++calls*25);if(calls==4) calls=0;
        count713=5;return 0;
    }
    snprintf(path,sizeof path,"%u/%s",current,which);
    FILE *fp=fopen(path,"rb");
    if(!fp){fprintf(stderr,"Missing fixture %s\n",path);assert(0);}
    unsigned size=fread(out+4,1,cap-4,fp);
    assert(fgetc(fp)==EOF);fclose(fp);
    assert(size>0);
    count713=size+4;
    out[0]=size>>24;out[1]=size>>16;out[2]=size>>8;out[3]=size;
    if(!strncmp(which,"B ",2)){
        assert(size<=GROUP85+1);
        if(out[4]) rle85++;else raw85++;
        if(broken && !strcmp(which,"B manual 0")) out[count713-1]^=1;
    }
    return 0;
}
unsigned current=8,raw85,rle85;
static void clearLog(void){pos=0;log713[0]=0;}
static struct vga_console console;
static unsigned draws,last;
void vga_progress10(struct vga_console *c,const char *a,const char *b)
{
    assert(strlen(a)<80 && strlen(b)<80);
    assert(strstr(log713,"Files to update:"));
    assert(!strstr(log713,"[  OK  ]"));
    assert(up10.pct>=last && up10.pct<=100 && up10.iso<=100);
    last=up10.pct;draws++;
    vga_write(c,a);vga_write(c,"\n");vga_write(c,b);vga_write(c,"\n");
}
static void check(unsigned serial,bool dry,bool login,const char *want){
    current=serial;draws=last=0;clearLog();
    update10(&console,"/root",dry,login);
    if(!strstr(log713,want)){fprintf(stderr,"Wanted %s: %s\n",want,log713);abort();}
    if(strstr(log713,"[FAILED]"))assert(!strstr(log713,"[  OK  ]"));
    assert(!busy);
}
int main(void){
    disk=fopen("scratch.img","r+b");assert(disk);
    assert(nullfs_mount() && nullfs_directory_init());nf_load();assert(rootfs_init());
    check(10,true,false,"Preview only.");
    assert(!exists85(INDEX713) && !exists85("/apps/manual") && !draws);
    check(10,false,true,"Installed gitmini");
    assert(exists85("/apps/gitmini") && !exists85("/apps/manual"));
    check(10,false,false,"Installed manual");
    assert(nsame("/apps/manual/readme","10",2) && draws>1);
    assert(!exists85(TEMP10) && !exists85(BACK10));
    check(10,false,false,"already current");assert(!draws);
    broken=1;check(11,false,false,"Rolled back");broken=0;
    assert(nsame("/apps/manual/readme","10",2) && nsame("/apps/gitmini/tool","10",2));
    assert(!exists85("/apps/.stage-manual"));
    check(11,false,false,"Updated manual");
    assert(nsame("/apps/gitmini/tool","11",2));
    assert(strstr(log713,"/apps/manual/readme")<strstr(log713,"Pulling update"));
    assert(strstr(log713,"ISO (host staging) - 100% done") && last==100);
    assert(strstr(log713,"[  OK  ]")>strstr(log713,"100% done"));
    assert(!exists85(TEMP10) && !exists85(BACK10));
    check(10,false,false,"Older or conflicting");
    check(12,false,false,"Refusing removal");
    assert(nsame("/apps/manual/readme","11",2));
    assert(nullfs_write_file("/apps/manual/readme","edit",4));
    check(13,false,false,"Changed or missing");
    assert(nsame("/apps/manual/readme","edit",4));
    assert(nullfs_mount() && nullfs_directory_init());
    assert(nsame("/apps/manual/readme","edit",4));
    fclose(disk);
    puts("PASS: preview, login, additions, file list, two progress rows, final status order, rollback, remount, edit/removal protection");
}
''',
'tools/publish10.py':r'''#!/usr/bin/env python3
"""Package the *local trusted* build, then export a data-only Git bundle and HTTPS directory."""
import argparse,base64,sys,subprocess,tempfile,runpy
from pathlib import Path
import npkg

import publish9
def extend(src):
    text=publish9.extend(src)
    mark='    if a.nano:repo=Nano9(repo)'
    if text.count(mark)!=1:raise ValueError('unexpected Chapter 9 helper')
    text=text.replace(mark,'    repo=Update10(repo,a)\n'+mark)
    inc=Path(__file__).with_name('relay10.inc').read_text()
    text=text.replace('class Handler(',inc+'\nclass Handler(')
    compile(text,'NullRepo','exec')
    return text

def export(helper,out):
    # Only invoked with the just-generated local Python helper, never downloaded code.
    h=runpy.run_path(str(helper))
    repo=h['Repo'](argparse.Namespace(local=None,origin=None,mirror=None))
    h['checkpackages9'](repo.read,repo.index)
    directory=out/'https'
    directory.mkdir()
    (directory/'index.bin').write_bytes(repo.index)
    (directory/'hello.bin').write_bytes(h['HELLO'])
    for name,encoded in h['EXTRA8'].items():
        if Path(name).name!=name:raise ValueError('invalid package file')
        (directory/name).write_bytes(base64.b64decode(encoded,validate=True))
    (directory/'system.bin').write_bytes(repo.get('system'))
    bundle=out/'NullPackages.bundle'
    with tempfile.TemporaryDirectory() as work:
        git=lambda *args:h['git9'](work,*args)
        git('init','--quiet','--template=','-b','main')
        for f in directory.iterdir():(Path(work)/f.name).write_bytes(f.read_bytes())
        git('add','-f','--','.')
        git('-c','user.name=NullOS','-c','user.email=release@nullos.invalid',
            'commit','-q','-m','NullOS packages '+str(repo.serial))
        git('bundle','create',str(bundle.resolve()),'refs/heads/main')
    print('Data-only Git bundle:',bundle)
    print('For HTTPS hosting, publish the contents of',directory,'(packages and ISO).')

def main(args):
    serial=int(args[0]);iso=Path(args[1])
    npkg.bundle(serial,iso,[Path(p) for p in args[2:]])
    helper=iso.parent/('NullRepo-'+str(serial)+'.py')
    helper.write_text(extend(helper.read_text()))
    export(helper,iso.parent)
if __name__=='__main__':main(sys.argv[1:])
''',
'tools/relay10.inc':r'''# Only NEW ISO copies. No guest paths, commands, mounts or replacement.
class Update10:
    def __init__(self,repo,a):
        self.repo=repo;self.a=a;self.home=Path(__file__).resolve().parent
        self.stage=self.home/'NullOS-staged'
        self.state=b'R';self.lock=threading.Lock()
        self.reset()
    def reset(self):
        if getattr(self,'tmp',None):
            self.tmp.close()
            Path(self.tmp.name).unlink(missing_ok=True)
        self.tmp=self.data=self.plan=None;self.pos=0
    def current(self):
        if isinstance(self.repo,Git9):
            with self.repo.lock:return self.repo.repo,self.repo.head
        return self.repo,None
    def refresh(self):
        try:
            fresh=Repo(self.a)
            checkpackages9(fresh.read,fresh.index)
            with self.lock:
                require(fresh.serial>self.repo.serial or fresh.index==self.repo.index,'older or conflicting release')
                self.repo=fresh;self.state=b'R'
        except Exception as e:
            print('Refresh failed:',e,flush=True)
            with self.lock:self.state=b'E'
    def status(self):
        if isinstance(self.repo,Git9):
            with self.repo.lock:s=self.repo.state
            return b'R' if s=='ready' else b'W' if s=='fetching' else b'E'
        with self.lock:return self.state
    def start(self):
        self.reset()
        if isinstance(self.repo,Git9):self.repo.serve(b'G FETCH')
        elif self.a.origin or self.a.local:
            with self.lock:
                if self.state!=b'W':
                    self.state=b'W'
                    threading.Thread(target=self.refresh,daemon=True).start()
        return self.status()
    @staticmethod
    def match(p,n,d):
        if p.is_symlink() or not p.is_file() or p.stat().st_size!=n:return False
        h=hashlib.sha256()
        with p.open('rb') as f:
            for block in iter(lambda:f.read(262144),b''):h.update(block)
        return h.digest()==d
    def check(self,serial):
        self.reset()
        repo,head=self.current()
        require(repo.serial==serial and self.status()==b'R','release changed')
        _,size,digest=repo.rows['system']
        require(32774<=size<=ISO_MAX,'bad ISO size')
        if LOCAL_ISO and self.match(self.home/LOCAL_ISO,size,digest):return b'C'
        require(not self.stage.is_symlink(),'staging link')
        dest=self.stage/(digest.hex()+'.iso')
        if self.match(dest,size,digest):return b'S'
        require(not dest.exists() and not dest.is_symlink(),'existing ISO mismatch')
        self.plan=(repo,head,dest,size,digest)
        return b'P'
    def step(self,serial):
        require(self.plan is not None,'no plan')
        repo,head,dest,size,digest=self.plan
        require(repo.serial==serial and self.current()==(repo,head),'release changed')
        if self.data is None:
            if head:
                ref=head+':system.bin'
                require(int(self.repo.git('cat-file','-s',ref))==size,'wrong Git ISO size')
                data=self.repo.git('cat-file','blob',ref,cap=size)
            else:data=repo.get('system')
            require(len(data)==size and data[32769:32774]==b'CD001' and sha(data)==digest,'bad ISO')
            self.stage.mkdir(mode=0o700,exist_ok=True)
            require(not self.stage.is_symlink(),'unsafe directory')
            self.tmp=tempfile.NamedTemporaryFile(dir=self.stage,suffix='.part',delete=False)
            self.data=data
        block=self.data[self.pos:self.pos+262144]
        require(self.tmp.write(block)==len(block),'short write')
        self.pos+=len(block)
        if self.pos<size:return bytes([100*self.pos//size])
        self.tmp.flush();os.fsync(self.tmp.fileno());self.tmp.close()
        path=Path(self.tmp.name)
        require(self.match(path,size,digest),'readback failed')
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
                    a.origin or ('local repository' if a.local else 'embedded catalog'))
                return label.removesuffix('.git').encode('ascii','replace')[:160]
            if q==b'U CANCEL':self.reset();return b'K'
            m=re.fullmatch(rb'U (CHECK|ISO) ([0-9]{1,10})',q)
            require(m is not None,'unknown operation')
            return (self.check if m[1]==b'CHECK' else self.step)(int(m[2]))
        except Exception as e:
            self.reset();print('Update denied:',e,flush=True);return b''
''',
'tools/release-10.sh':r'''#!/usr/bin/env bash
# Build new userspace packages against the unchanged Chapter 10 ISO.
# The currently running VM doesn't need to reattach the ISO.
set -euo pipefail
cd "$(dirname "$0")/.."
serial=${1:?usage: bash tools/release-10.sh NEW_SERIAL PREVIOUS_ISO [extra.npkg ...]}
image=${2:?give the exact 10.0 ISO that is already in use}
shift 2
[[ $serial =~ ^[1-9][0-9]{0,9}$ ]] && ((serial>=2 && serial<=4294967295)) || exit 1
test -f "$HOME/.config/nullos/release713.pem" || { echo "Original signing key required";exit 1; }
test -f "$image" || { echo "Missing ISO";exit 1; }
out=build-10-$serial
mkdir "$out"
cp -- "$image" "$out/NullOS-10.0.iso"
bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
python3 tools/publish10.py "$serial" "$out/NullOS-10.0.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$@"
echo "Move only the new NullPackages.bundle to the host. Keep your old helper running."
''',
'tools/test-10.py':r'''"""No network or production key required. Build and test only local fixtures."""
import contextlib,io,runpy,shutil,sys,tempfile,time,subprocess as sp
from pathlib import Path
from types import SimpleNamespace
import npkg,publish10

def run(*args,**kw):sp.run(args,check=True,timeout=100,**kw)
def suite(w):
    for unit in ['kernel/shell/commands.c','kernel/shell/shell.c','kernel/drivers/vga.c']:
        run('gcc','-m64','-ffreestanding','-mno-red-zone','-mgeneral-regs-only','-fno-stack-protector',
            '-fno-pie','-Os','-std=c11','-Wall','-Wextra','-Werror','-c',unit,'-o',w/'test.o')
    key=w/'test.pem'
    run('openssl','genrsa','-out',key,'2048',stderr=sp.DEVNULL)
    m=sp.check_output(['openssl','rsa','-in',key,'-noout','-modulus'],text=True).strip().split('=')[1].lower()
    (w/'release_key.h').write_text('static const uint8_t modulus713[256]={'+','.join(map(str,bytes.fromhex(m)))+'};\n')
    shutil.copyfile('kernel/security/release.c',w/'release.c')
    lib=npkg.repo
    (w/'relay.py').write_text(Path(lib.__file__).read_text().replace(format(lib.MODULUS,'x'),m))
    lib.__file__=str(w/'relay.py');lib.KEY=key;lib.MODULUS=int(m,16)
    for i in range(10,14):
        d=w/str(i);d.mkdir()
        iso=d/'NullOS.iso';iso.write_bytes(bytes(32769)+b'CD001'+bytes([i])*810000)
        git=d/'gitmini.npkg';docs=d/'manual.npkg'
        git.write_bytes(npkg.pack2('gitmini',i,{'tool':str(i).encode()},{}))
        files={'big.txt':b'abc'*33000}
        if i!=12:files['readme']=str(i).encode()
        docs.write_bytes(npkg.pack2('manual',i,files,{'gitmini':i}))
        with contextlib.redirect_stdout(io.StringIO()):
            publish10.main([str(i),iso,git,docs])
        h=runpy.run_path(str(d/f'NullRepo-{i}.py'))
        a=SimpleNamespace(local=None,origin=None,mirror=None,git_bundle=None,git_url=None)
        base=h['Repo'](a)
        for name in base.rows:
            if name!='system':(d/('GET '+name)).write_bytes(base.serve(b'GET '+name.encode()))
        for leaf in h['EXTRA8']:
            if leaf.endswith('.blk'):
                k,b,_=leaf.split('.');req='B '+k+' '+b
                (d/req).write_bytes(base.serve(req.encode()))
        for k,v in {'INDEX':base.index,'U START':b'R','U SOURCE':b'https://github.com/notquota/nullOS',
                    'U CANCEL':b'K',f'U CHECK {i}':b'P' if i==11 else b'C'}.items():(d/k).write_bytes(v)
    h=runpy.run_path(str(w/'10/NullRepo-10.py'))
    bundle=w/'local.bundle';shutil.copyfile(w/'10/NullPackages.bundle',bundle)
    a.git_bundle=bundle
    git=h['Git9'](str(bundle),h['Repo'](a))
    server=h['Update10'](git,a)
    assert server.serve(b'U SOURCE')==b'NullPackages.bundle'
    assert server.serve(b'U CHECK 10')==b'C'
    shutil.copyfile(w/'11/NullPackages.bundle',bundle)
    state=server.serve(b'U START')
    for _ in range(500):
        if state!=b'W':break
        time.sleep(.02);state=server.serve(b'U STATE')
    assert state==b'R' and server.serve(b'U CHECK 11')==b'P'
    assert server.serve(b'U ISO 11')[0]<100
    assert server.serve(b'U CANCEL')==b'K' and not list(server.stage.iterdir())
    assert server.serve(b'U CHECK 11')==b'P'
    steps=[server.serve(b'U ISO 11')[0] for _ in range(4)]
    assert steps==sorted(steps) and 0<steps[0]<100 and steps[-1]==100
    assert server.serve(b'U CHECK 11')==b'S'
    out=list(server.stage.glob('*.iso'));assert len(out)==1
    assert out[0].read_bytes()==(w/'11/NullOS.iso').read_bytes()
    out[0].write_bytes(b"conflict")
    with contextlib.redirect_stdout(io.StringIO()):assert not server.serve(b'U CHECK 11')
    assert out[0].read_bytes()==b"conflict"
    assert (w/'10/NullOS.iso').read_bytes()[-1]==10
    git.tmp.cleanup()
    print('PASS: real Git refresh, unchanged ISO, cancellation, verified exclusive staging',steps,flush=True)
    run('gcc','-std=c11','-Wall','-Wextra','-Werror','-m64','-Os','-mgeneral-regs-only',
        '-no-pie','-fdata-sections','-ffunction-sections','-Wl,--gc-sections','-I.','-Ikernel/security',
        'tools/model10.c',w/'release.c','kernel/security/crypto.c','kernel/fs/directory.c',
        'kernel/fs/nullfs.c','kernel/fs/remove.c','kernel/fs/rootfs.c','-o',w/'suite')
    with (w/'scratch.img').open('wb') as f:f.truncate(96*1024**2)
    run(sys.executable,'tools/format-nullfs.py',w/'scratch.img')
    run(w/'suite',cwd=w)
if __name__=='__main__':
    if not __debug__:sys.exit('Use normal Python, not -O.')
    with tempfile.TemporaryDirectory(prefix='nullos10-') as d:suite(Path(d))
''',
'tools/CHAPTER-10.md':r'''# NullOS 10.0 — AST update

Start with the Chapter 9.8 source tree. Run on x86-64 Linux from the repo root.
Keep the original signing key private, and use your own firmware. Use a fresh
release number above the highest catalog serial you have published or accepted.
Replace 10 in the release-number positions below if necessary.

    python3 tools/nullos-10.py --check
    python3 tools/nullos-10.py
    bash tools/build-10.sh 10
    python3 tools/branch10.py build-10-10/NullPackages.bundle

The last command verifies the bundle locally. It does not push.
The installer stages the same tests when installing, so --check is optional.
No code changes are made to GitHub by the installer. Commit your source changes
separately. Restore unedited sources using the printed --undo command. A source
rollback does not roll back a disk, accepted release number or VM.

## First boot

Take a VirtualBox snapshot. Shut down, keep your VDI and Chapter 9 NAT localhost
setting. Replace the optical ISO once with NullOS-10.0.iso. Put NullRepo-10.py,
NullPackages.bundle and the ISO from build-10-10 together in a Windows folder.
Stop the old relay, then start your locally built helper in PowerShell:

    git --version
    py -3 .\NullRepo-10.py serve --git-bundle .\NullPackages.bundle

Keep this terminal open. You can append --nano for the existing paired editor.
For GitHub mode see below. Do not open port 4713 to other hosts. A different or
older helper does not implement the new protocol.

At an authenticated root shell:

    ast version
    ast net test
    ast update --plan
    ast update
    ast verify gitmini
    ast verify posix9
    ast update

Connected root login tries to install or refresh gitmini and its dependencies
from the signed catalog. It is not a native upstream Git installation. Skip
when offline or when a password change is mandatory; use ast update after DHCP.
This login check may advance the catalog even if you only plan to preview
other packages. A failed check does not block access to the shell.

## Status display and behavior

The initial Git refresh has unknown size. After obtaining signed manifests,
the screen lists every package payload path being written plus receipts,
manifests, catalogs, and any host ISO change. The top progress row measures
verified uncompressed payload bytes received by NullOS from the relay. It is
not the Git server's wire percentage. The second row measures 256 KiB writes of
the new image to a separate host file and reaches 100% only after readback and
publication. Small packages can finish in a single jump. Scroll back for long
lists. Local mode shows the bundle name, not a made-up GitHub URL.

The relay never changes a mounted ISO. If the signed ISO matches the original
host file it is skipped. Otherwise check NullOS-staged next to the helper for
a SHA-256-named .iso. This needs a writable folder with hard links, e.g. NTFS.
The SHA-256 and ISO magic are checked, not bootability. This release does not
modify the bootloader or boot from the VDI. To run a new kernel, attach the
new verified ISO and reboot. An ISO can remain staged if a later guest step fails.

ast update installs new signed NPKG v2 apps and updates older ones including
dependencies. Raw files and v1 packages are not auto-installed. Packages not
in the catalog stay installed. No removal of a previously installed payload
path is accepted. Unexpected or modified package files abort the update;
keep personal data outside /apps. New revisions stage entire package directories,
so unchanged payloads can be rewritten. Superseded copies and temporary files
are cleaned up after success. This policy applies to ast update, not explicit
ast remove or ast upgrade NAME. The transaction can roll back detected errors;
it is not a power-loss journal. Never interrupt an update. If an index or
rollback warning appears, preserve your VDI and inspect previous or staged
files before trying again. Use ast update --index for the old catalog-only
operation without initiating Git fetch. --plan refreshes the host cache and
previews guest changes without installing packages or writing an ISO.

## GitHub mode (optional, public)

notquota/nullOS main contains source, not installer artifacts. The uploader
uses a separate nullos-releases branch. Verify that all packages, embedded
firmware and ISO contents are appropriate to publish publicly. Use only your
own trusted builds. The following opt-in command publishes a real branch:

    python3 tools/branch10.py build-10-10/NullPackages.bundle --push

It checks the catalog signature, all payloads, expected file list and ISO,
then uses a normal non-force push. It does not push source code or change
main. Requires GitHub write access. Run on Windows instead of bundle mode:

    py -3 .\NullRepo-10.py serve --git-url https://github.com/notquota/nullOS.git --branch nullos-releases

Git traffic is between the host helper and GitHub. The guest independently
checks signed manifests and file hashes. Only use a trusted public release repo.

## Repeat without remounting for app-only releases

    bash tools/release-10.sh 11 build-10-10/NullOS-10.0.iso

Pass any additional .npkg files after the ISO (or after the serial for a full
build), including their dependencies. Supply packages you want to keep listed.
Use a new serial for every publication. Do not reissue a different binary at
the same app revision. For local testing, download the new bundle completely,
then replace only NullPackages.bundle on Windows. Keep the original helper
running. For GitHub mode publish the new bundle to the same release branch:

    python3 tools/branch10.py build-10-11/NullPackages.bundle --push

Then in NullOS:

    ast update --plan
    ast update

Guest apps run the new version on the next launch. No ISO swap, VM reboot,
or new Python helper is needed for these user-space package updates.
''',
}
if __name__=='__main__':
    try:main(sys.argv[1:])
    except (OSError,subprocess.CalledProcessError,subprocess.TimeoutExpired) as e:
        stop('NullOS 10 installation stopped: '+str(e))

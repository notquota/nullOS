#!/usr/bin/env python3
"""Chapter 8.1-8.2 + initial data installation and NullEdit for NullOS 7.13.
From the project root, use --check, no arguments to install, --test to recheck,
or --undo build-backup-82-... to restore source files (never VM data).
Requires a working Chapter 7.13 checkout plus the original signing key to bundle.
"""
from pathlib import Path
import hashlib,sys,tempfile,subprocess,shutil,json,os
S=Path('kernel/shell')
D=Path('kernel/drivers')
K=Path('kernel/security')
T=Path('tools')
FILES=[D/'keyboard.c',D/'keys.h',D/'vga.c',S/'shell.c',S/'commands.c',S/'access.inc',S/'ast.inc',S/'repo.inc',S/'help.c',K/'release.h',T/'repo713.py']
NEW=[S/'editor8.inc',S/'npkg.inc',T/'npkg.py']
def stop(why): raise SystemExit(why)
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def change():
    for p in NEW:
        if p.exists(): stop(str(p)+' exists. Run --test if installed.')
    out={p:p.read_text() for p in FILES}
    def edit(p,a,b,count=1):
        if out[p].count(a)!=count: stop(str(p)+': unexpected source around '+a[:52]+'; stopped.')
        out[p]=out[p].replace(a,b)
    edit(D/'keys.h','#endif',"""#define KEY_UP          ((char)5)
#define KEY_DOWN        ((char)6)
#define KEY_LEFT        ((char)7)
#define KEY_RIGHT       ((char)12)
#define KEY_HOME        ((char)14)
#define KEY_END         ((char)16)
#define KEY_DEL         ((char)17)
#define KEY_CANCEL      ((char)18)
#endif""")
    kb=D/'keyboard.c'
    edit(kb,'static unsigned shifts DATA = 0;', 'static unsigned ctrls DATA = 0;\nstatic unsigned shifts DATA = 0;')
    edit(kb,'shifts = 0;', 'shifts = ctrls = 0;',2)
    edit(kb,'    /* Shift keys */','''    if(key==0x1d){
        unsigned mask=was_extended?2u:1u;
        if(released) ctrls&=~mask;
        else ctrls|=mask;
        return;
    }

    /* Shift keys */''')
    edit(kb,'    if (was_extended)\n        return;','''    if (was_extended) {
        switch(key){
        case 0x48: ps2_enqueue(KEY_UP);break;
        case 0x50: ps2_enqueue(KEY_DOWN);break;
        case 0x4b: ps2_enqueue(KEY_LEFT);break;
        case 0x4d: ps2_enqueue(KEY_RIGHT);break;
        case 0x47: ps2_enqueue(KEY_HOME);break;
        case 0x4f: ps2_enqueue(KEY_END);break;
        case 0x53: ps2_enqueue(KEY_DEL);break;
        case 0x1c: ps2_enqueue('\\n');break;
        }
        return;
    }
    if(key==1){ps2_enqueue(27);return;}
    if(key==15){ps2_enqueue('\\t');return;}
    if(ctrls){
        char ch=normal[key];
        if(ch=='c') ps2_enqueue(KEY_CANCEL);
        else if(ch=='x'||ch=='o'||ch=='s'||ch=='w'||ch=='k'||ch=='u'||ch=='z')
            ps2_enqueue((char)(ch-'a'+1));
        return;
    }''')
    out[D/'vga.c']+="""

/* Alternate screen without appending file contents to shell history. */
void vga_overlay(const struct vga_console *c,const uint16_t *pixels,unsigned y,unsigned x)
{
    if(!pixels){render(c);return;}
    if(x>=WIDTH || y>=HEIGHT) return;
    for(unsigned i=0;i<WIDTH*HEIGHT;i++) VIDEO[i]=pixels[i];
    struct vga_console loc=*c;
    loc.row=y;loc.column=x;
    update_cursor(&loc);
}
"""
    out[S/'shell.c']+="\n/* Shares network polling and the session timeout. */\nchar editor_read_key(void){return read_key();}\n"
    edit(S/'commands.c','#include "ast.inc"','#include "ast.inc"\n#include "editor8.inc"')
    edit(S/'commands.c','    if(ip_cmd(console,line,argument))', '''    if(equal(line,"nano") || equal(line,"nulledit")){
        editor8(console,cwd,session,cfg,argument);
        return true;
    }
    if(ip_cmd(console,line,argument))''')
    edit(S/'commands.c','ast_run(console,session,cfg,argument);','ast_run(console,session,cfg,argument,cwd);')
    edit(S/'access.inc','Files: pwd cd ls cat mkdir touch write chmod rm rmdir','Files: pwd cd ls cat mkdir touch write nano chmod rm rmdir')
    edit(S/'ast.inc','struct system_config *cfg,char *arg)\n{\n    unsigned n=length(arg);',
        'struct system_config *cfg,char *arg,const char *cwd)\n{\n    unsigned n=length(arg);')
    edit(S/'ast.inc','    if(repo713(c,s->uid,arg,rest)) return;', '''    if(equal(arg,"install") || equal(arg,"verify") || equal(arg,"remove")){
        if(s->uid){print_line(c,"Root required.");return;}
        if(!nname(rest)){print_line(c,"Expected a package name.");return;}
        if(equal(arg,"install")) package713(c,rest,true,false,false);
        else nlocal(c,rest,equal(arg,"remove"),cwd);
        return;
    }
    if(repo713(c,s->uid,arg,rest)) return;''')
    edit(S/'ast.inc','AST 1.1  |  NullOS networking 7.13','AST 1.2  |  NullOS 8.2  |  net 7.13')
    edit(S/'ast.inc','    {"update","update",','''    {"install","install NAME","Install signed data; NPKG files go into /apps/NAME."},
    {"verify","verify NAME","Verify a local NPKG against its signed catalog."},
    {"remove","remove NAME","Remove an unmodified NPKG and its receipt."},
    {"update","update",''')
    edit(S/'repo.inc','static void package713(', '#include "npkg.inc"\nstatic void package713(')
    edit(S/'repo.inc','        print_line(c,"100%  SHA-256 verified.");','''        print_line(c,"100%  SHA-256 verified.");
        if(install && n>=4 && be713(bytes713+4)==0x4e504b47){
            ninstall(c,row,end+256,bytes713+4,n);
            return;
        }''')
    edit(S/'help.c','    {"Files","ls",','''    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"Text","nano","nano FILE","NullEdit: ^O save, ^X exit, ^W find. Root: /etc/nullos.conf"},
    {"Files","ls",''')
    edit(S/'help.c','Report whether the updater is available.','Refresh the signed repository catalog.')
    edit(K/'release.h','ITEM_MAX=32768','ITEM_MAX=262144')
    edit(T/'repo713.py','MAX=32768','MAX=262144\nEXTRA8={}')
    edit(T/'repo713.py','            return {"index.bin":DEMO','            if leaf in EXTRA8: return base64.b64decode(EXTRA8[leaf],validate=True)\n            return {"index.bin":DEMO')
    out.update(dict(zip(NEW,[EDITOR,NPKG,BUILDER])))
    return out

def test(root):
    import importlib.util,re
    def run(*cmd,**kw):
        subprocess.run(list(map(str,cmd)),cwd=root,check=True,timeout=60,**kw)
    def module(file):
        spec=importlib.util.spec_from_file_location(file.stem,file)
        mod=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    with tempfile.TemporaryDirectory(prefix='nullos8-tests-') as temp:
        w=Path(temp)
        sys.path.insert(0,str(root/'tools'))
        pkg=module(root/T/'npkg.py')
        relay=pkg.repo
        relay.parse(relay.DEMO)
        mod=bytes(int(x,16) for x in re.findall(r'0x([a-f0-9A-F]{2})',(root/K/'release_key.h').read_text()))
        if len(mod)!=256 or relay.MODULUS!=int.from_bytes(mod,'big'): stop('7.13 public keys disagree.')
        data=pkg.build('guide',4,{'start.txt':b'hello','test.bin':bytes(range(256))*300,'zero':b''})
        assert pkg.parse(data)[2]['start.txt']==b'hello'
        for bad in [data[:-1],data+b'!',data[:40]+b'../'+data[43:],data[:124]+b'X'+data[125:]]:
            try: pkg.parse(bad)
            except ValueError: pass
            else: stop('Parser accepted bad input.')
        link=w/'guide.npkg';link.write_bytes(data)
        print('PASS: NPKG host builder and parser',flush=True)
        common=['gcc','-m64','-std=c11','-Wall','-Wextra','-Werror','-Os','-mgeneral-regs-only']
        for file in [D/'keyboard.c',D/'vga.c',S/'commands.c',S/'shell.c',S/'help.c',K/'release.c']:
            obj=w/(file.stem+'.o')
            run(*common,'-ffreestanding','-fno-stack-protector','-fno-pie','-mno-red-zone','-c',file,'-o',obj)
            if re.search(r'\s[bBC]\s',subprocess.check_output(['nm',obj],text=True)):
                stop('Unexpected BSS: '+str(file))
        opts=['-no-pie','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-I.']
        (w/'keys.c').write_text(KEYTEST)
        run(*common,*opts,w/'keys.c','-o',w/'keys')
        run(w/'keys')
        # This private test key never reaches the user's tree or signing key.
        key=w/'test.pem'
        run('openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:2048','-out',key,stderr=subprocess.DEVNULL)
        hexkey=subprocess.check_output(['openssl','rsa','-in',key,'-noout','-modulus'],text=True).strip().split('=')[1]
        modulus=bytes.fromhex(hexkey)
        (w/'release_key.h').write_text('static const uint8_t modulus713[256]={'+','.join(map(str,modulus))+'};\n')
        shutil.copyfile(root/K/'release.c',w/'release.c')
        # Sign the temporary test catalog, using the actual packer and relay.
        original=Path(relay.__file__).read_text()
        (w/'relay.py').write_text(original.replace(format(relay.MODULUS,'x'),hexkey.lower()))
        relay.__file__=str(w/'relay.py')
        relay.KEY=key;relay.MODULUS=int(hexkey,16)
        iso=w/'fake.iso';iso.write_bytes(bytes(32769)+b'CD001')
        with open(os.devnull,'w') as dev:
            import contextlib
            with contextlib.redirect_stdout(dev): pkg.bundle(9,iso,[link])
        server=module(w/'NullRepo-9.py')
        from types import SimpleNamespace
        demo=server.Repo(SimpleNamespace(local=None,origin=None,mirror=None))
        assert demo.serve(b'GET guide')==data
        (w/'index').write_bytes(demo.index)
        # The first entry is legacy hello; exercise the parser against row two.
        (w/'test.c').write_text(TEST)
        run(*common,*opts,'-Ikernel/security',w/'test.c',w/'release.c',K/'crypto.c',K/'identity.c',
            'kernel/core/config.c','kernel/fs/directory.c','kernel/fs/nullfs.c','kernel/fs/rootfs.c',
            'kernel/fs/remove.c','-o',w/'test')
        image=w/'test.img'
        with image.open('wb') as f: f.truncate(96*1024**2)
        run(sys.executable,T/'format-nullfs.py',image)
        run(w/'test',image,w/'index',link)

def restore(b,old):
    for p in FILES: shutil.copy2(b/p,p)
    for p in NEW:
        if p.exists(): p.unlink()

def main(args):
    sys.dont_write_bytecode=True
    if not __debug__: stop('Do not use python -O: tests require assertions.')
    root=Path.cwd()
    if any(not p.is_file() for p in FILES+[K/'release_key.h',T/'format-nullfs.py']):
        stop('Run at the root of your working 7.13 source tree, not a pre-7.13 checkout.')
    for p in FILES+NEW:
        if p.resolve()!=root/p: stop('Refusing symlink: '+str(p))
    if args==['--test']:
        if any(not p.is_file() for p in NEW): stop('Install first or use --check.')
        return test(root)
    if len(args)==2 and args[0]=='--undo':
        b=Path(args[1]).resolve()
        if b.parent!=root or not b.name.startswith('build-backup-82-'): stop('Wrong backup folder.')
        old,new=json.loads((b/'manifest.json').read_text())
        for p in FILES+NEW:
            if digest(p)!=new[str(p)] or digest(b/p)!=old[str(p)]: stop('Source or backup changed: '+str(p))
        restore(b,old)
        print('Previous sources restored. No VM data changed.');return
    if args not in ([],['--check']): stop('Use --check, --test, --undo BACKUP, or no options.')
    old={str(p):digest(p) for p in FILES+NEW}
    out=change()
    with tempfile.TemporaryDirectory(prefix='nullos82-') as td:
        stage=Path(td)
        shutil.copytree('kernel',stage/'kernel',symlinks=True)
        (stage/T).mkdir()
        shutil.copyfile(T/'format-nullfs.py',stage/T/'format-nullfs.py')
        for p,src in out.items():
            if (stage/p).resolve()!=stage/p: stop('Unexpected symlink.')
            (stage/p).write_text(src)
        test(stage)
        if args: print('Preflight passed. No source files changed.');return
        if any(digest(p)!=old[str(p)] for p in out): stop('Sources changed, stopping.')
        b=Path(tempfile.mkdtemp(prefix='build-backup-82-',dir='.'))
        for p in FILES:
            (b/p).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,b/p)
        (b/'manifest.json').write_text(json.dumps([old,{str(p):digest(stage/p) for p in out}]))
        try:
            for p in out: shutil.copyfile(stage/p,p)
        except BaseException:
            restore(b,old);raise
        print('NullOS 8.2 installed. Undo sources: python3 tools/nullos-82.py --undo',b.name)

EDITOR=r'''/* NullEdit: terminal application in shell context. No libc or extra heap. */
#include "../drivers/keys.h"
extern char editor_read_key(void);
extern void vga_overlay(const struct vga_console *,const uint16_t *,unsigned,unsigned);

enum { EMAX=16384, EROWS=21, ECOLS=80 };
typedef struct {
    char buf[EMAX+1],clip[EMAX],find[57],snapshot[EMAX+1];
    unsigned len,pos,top,left,goal,clips,lastpos,lastlen;
    bool changed,undo,wasdirty,creating,config,quit,search;
    char path[SHELL_PATH_CAPACITY];
    const char *msg;
    uint16_t screen[2000];
} Editor;
static Editor ed __attribute__((section(".data")))={0};

static unsigned e_start(unsigned i)
{
    while(i && ed.buf[i-1]!='\n') --i;
    return i;
}
static unsigned e_end(unsigned i)
{
    while(i<ed.len && ed.buf[i]!='\n') ++i;
    return i;
}
static unsigned e_width(unsigned col,char ch)
{
    return ch=='\t'?4-col%4:1;
}
static unsigned e_col(unsigned i)
{
    unsigned x=0;
    for(unsigned j=e_start(i);j<i;j++) x+=e_width(x,ed.buf[j]);
    return x;
}
static void e_vertical(bool down,unsigned count)
{
    unsigned i=e_start(ed.pos);
    while(count--){
        if(down){
            unsigned end=e_end(i);
            if(end==ed.len) break;
            i=end+1;
        }else{
            if(!i) break;
            i=e_start(i-1);
        }
    }
    unsigned col=0;
    while(i<ed.len && ed.buf[i]!='\n'){
        unsigned next=col+e_width(col,ed.buf[i]);
        if(next>ed.goal) break;
        col=next;i++;
    }
    ed.pos=i;
}
static void e_bar(unsigned y,unsigned attr)
{
    for(unsigned i=0;i<80;i++) ed.screen[y*80+i]=(uint16_t)(attr*256+32);
}
static unsigned e_text(unsigned y,unsigned x,const char *s,unsigned limit)
{
    while(*s && x<limit){
        unsigned p=y*80+x++;
        ed.screen[p]=(ed.screen[p]&0xff00)|(unsigned char)*s++;
    }
    return x;
}
static unsigned e_num(unsigned x,unsigned v)
{
    char buf[12]={0};
    unsigned i=11;
    do {buf[--i]=(char)('0'+v%10);v/=10;}while(v);
    return e_text(22,x,buf+i,80);
}
static void e_draw(struct vga_console *c)
{
    unsigned line=0,col=e_col(ed.pos);
    for(unsigned i=0;i<ed.pos;i++) line+=ed.buf[i]=='\n';
    if(line<ed.top) ed.top=line;
    if(line>=ed.top+EROWS) ed.top=line-EROWS+1;
    if(col<ed.left) ed.left=col;
    if(col>=ed.left+ECOLS) ed.left=col-ECOLS+1;
    if(col<ECOLS) ed.left=0;
    e_bar(0,0x1f);
    e_text(0,1,"NullEdit",10);
    unsigned len=length(ed.path);
    e_text(0,11,ed.path+(len>56?len-56:0),67);
    e_text(0,69,ed.changed?"Modified":ed.creating?"New file":ed.config?"Settings":"",80);
    unsigned i=0;
    for(unsigned j=0;j<ed.top && i<ed.len;j++) i=e_end(i)+1;
    for(unsigned y=1;y<=EROWS;y++){
        e_bar(y,0x07);
        unsigned x=0;
        while(i<ed.len && ed.buf[i]!='\n'){
            char ch=ed.buf[i++];
            if(x>=ed.left && x<ed.left+80 && ch!='\t')
                ed.screen[y*80+x-ed.left]=(uint16_t)(0x0700|(unsigned char)ch);
            x+=e_width(x,ch);
        }
        if(i<ed.len) i++;
    }
    unsigned cy=line-ed.top+1,cx=col-ed.left;
    e_bar(22,0x70);e_bar(23,0x0b);e_bar(24,0x07);
    if(ed.quit) e_text(22,1,"Save changes?   Y Save   N Discard   Esc Cancel",80);
    else if(ed.search){
        e_text(22,1,"Find: ",7);cx=e_text(22,7,ed.find,78);cy=22;
    }else{
        e_text(22,1,ed.msg?ed.msg:"",57);
        unsigned x=e_num(e_text(22,58,"Ln ",80),line+1);
        e_num(e_text(22,x,"  Col ",80),col+1);
    }
    e_text(23,1,"^O Save     ^X Exit      ^W Find     ^K Cut line   ^U Paste    ^Z Undo",80);
    e_text(24,1,"Arrows Move   Home/End   PgUp/PgDn   ^S Save   Esc Cancel   ^ = Ctrl",80);
    vga_overlay(c,ed.screen,cy,cx);
}
static bool e_change(unsigned erase,const char *add,unsigned size)
{
    if(size>EMAX-(ed.len-erase)){ed.msg="File limit: 16384 bytes.";return false;}
    for(unsigned i=0;i<=ed.len;i++) ed.snapshot[i]=ed.buf[i];
    ed.lastpos=ed.pos;ed.lastlen=ed.len;ed.wasdirty=ed.changed;ed.undo=true;
    for(unsigned i=0;i<size;i++) ed.buf[ed.pos+i]=add[i];
    for(unsigned i=ed.pos+erase;i<=ed.len;i++) ed.buf[i-erase+size]=ed.snapshot[i];
    ed.len=ed.len-erase+size;ed.pos+=size;ed.changed=true;
    return true;
}
/* Settings are presented as text but persisted through the original binary API. */
static bool e_config(struct system_config *cfg)
{
    struct system_config next={0};
    bool host=false,clock=false;
    for(unsigned i=0;i<ed.len;){
        unsigned end=e_end(i);
        char line[80]={0};
        if(end-i>=sizeof line) return false;
        for(unsigned j=i;j<end;j++) line[j-i]=ed.buf[j];
        i=end+1;
        if(!line[0]) continue;
        unsigned k=0;
        while(line[k] && line[k]!='=') k++;
        if(!line[k]) return false;
        line[k++]=0;
        if(!host && equal(line,"hostname") && config_valid_hostname(line+k)){
            copy_string(next.hostname,line+k);host=true;
        }else if(!clock && equal(line,"clock") && (equal(line+k,"12") || equal(line+k,"24"))){
            next.clock_24h=equal(line+k,"24");clock=true;
        }else return false;
    }
    if(!host || !clock) return false;
    if(!config_save(&next)){ed.msg="Settings write or verification failed.";return false;}
    *cfg=next;
    return true;
}
static bool e_allowed(const struct shell_session *s,bool exists)
{
    if(protected_file(ed.path) || reserved_dir(ed.path) ||
       equal(ed.path,"/var/lib/ast-index") || ancestor("/var/lib/packages",ed.path))
        return false;
    if(!s->uid) return true;
    return traverse(s,ed.path) && ancestor(s->home,ed.path) &&
           (exists?allowed_bits(s,ed.path,6):can_create(s,ed.path));
}
static bool e_open(const struct shell_session *s,struct system_config *cfg)
{
    if(equal(ed.path,CONFIG_PATH)){
        if(s->uid || !cfg) return false;
        ed.config=true;
        copy_string(ed.buf,"hostname=");
        copy_string(ed.buf+9,cfg->hostname);
        copy_string(ed.buf+length(ed.buf),cfg->clock_24h?"\nclock=24\n":"\nclock=12\n");
        ed.len=length(ed.buf);
        ed.msg="Hostname: lowercase a-z, 0-9, hyphens. Clock: 12 or 24.";
        return true;
    }
    struct nullfs_entry file;
    bool exists=nullfs_lookup(ed.path,&file);
    if(!e_allowed(s,exists)) return false;
    if(!exists){ed.creating=true;ed.msg="New file. Ctrl+O to create.";return true;}
    ed.msg="Expected a plain text file up to 16 KiB.";
    if(file.type!=NULLFS_FILE || !nullfs_read_file(ed.path,ed.buf,EMAX,&ed.len)) return false;
    for(unsigned i=0;i<ed.len;i++){
        unsigned char ch=ed.buf[i];
        if(ch!='\n' && ch!='\t' && (ch<32 || ch>126)){
            ed.msg="Only ASCII text with LF newlines is supported.";return false;
        }
    }
    ed.msg="Opened.";
    return true;
}
static bool e_save(const struct shell_session *s,struct system_config *cfg)
{
    if(ed.config){
        ed.msg="Use hostname=NAME and clock=12 or clock=24.";
        if(s->uid || !cfg || !e_config(cfg)) return false;
    }else{
        struct nullfs_entry file;
        bool exists=nullfs_lookup(ed.path,&file);
        ed.msg="Access denied or file state changed.";
        if(exists==ed.creating || !e_allowed(s,exists)) return false;
        if(!exists){
            ed.msg="Cannot create file. Check directory and space.";
            if(!nullfs_create_entry(ed.path,NULLFS_FILE,0)) return false;
            unsigned mode=0600,uid=s->uid;
            if(!nf_attr(ed.path,&mode,&uid,true)){
                (void)nullfs_unlink(ed.path);return false;
            }
            ed.creating=false;
        }
        ed.msg="Save failed. Check free space; buffer retained.";
        if(!nullfs_write_file(ed.path,ed.buf,ed.len)) return false;
        uint32_t got=0;
        ed.msg="Readback failed. Check disk before exiting.";
        ed.undo=false;
        if(!nullfs_read_file(ed.path,ed.snapshot,EMAX,&got) || got!=ed.len ||
           !crypto_equal((uint8_t *)ed.snapshot,(uint8_t *)ed.buf,got)) return false;
    }
    ed.changed=false;ed.undo=false;ed.msg="Saved and verified.";
    return true;
}
static void e_find(void)
{
    unsigned n=length(ed.find);
    if(!n) return;
    for(unsigned j=1;j<=ed.len;j++){
        unsigned p=(ed.pos+j)%ed.len;
        if(n<=ed.len-p && crypto_equal((uint8_t *)ed.buf+p,(uint8_t *)ed.find,n)){
            ed.pos=p;ed.goal=e_col(p);ed.msg="Match.";return;
        }
    }
    ed.msg="Not found.";
}
static bool e_key(char key,const struct shell_session *s,struct system_config *cfg)
{
    ed.msg=0;
    if(ed.quit){
        if(key=='n' || key=='N') return false;
        if(key==27 || key==KEY_CANCEL) ed.quit=false;
        if(key=='y' || key=='Y'){
            ed.quit=false;
            if(e_save(s,cfg)) return false;
        }
        return true;
    }
    if(ed.search){
        unsigned n=length(ed.find);
        if(key==27 || key==KEY_CANCEL) ed.search=false;
        else if(key=='\n'){ed.search=false;e_find();}
        else if(key=='\b' && n) ed.find[n-1]=0;
        else if(key>=32 && key<=126 && n<sizeof ed.find-1){
            ed.find[n]=key;ed.find[n+1]=0;
        }
        return true;
    }
    switch(key){
    case 24: if(!ed.changed) return false;
             ed.quit=true;break;
    case 19: case 15: (void)e_save(s,cfg);break;
    case 23: ed.search=true;ed.find[0]=0;break;
    case 26:
        if(!ed.undo){ed.msg="Nothing to undo.";break;}
        for(unsigned i=0;i<=ed.lastlen;i++) ed.buf[i]=ed.snapshot[i];
        ed.len=ed.lastlen;ed.pos=ed.lastpos;ed.changed=ed.wasdirty;ed.undo=false;break;
    case 11:{
        unsigned was=ed.pos,start=e_start(was),end=e_end(was);
        if(end<ed.len) end++;
        if(start==end) break;
        ed.clips=end-start;
        for(unsigned i=0;i<ed.clips;i++) ed.clip[i]=ed.buf[start+i];
        ed.pos=start;e_change(ed.clips,0,0);ed.lastpos=was;break;
    }
    case 21: if(ed.clips) e_change(0,ed.clip,ed.clips);break;
    case KEY_UP: case KEY_DOWN: case KEY_SCROLL_UP: case KEY_SCROLL_DOWN:
    case KEY_PAGE_UP: case KEY_PAGE_DOWN:
        e_vertical(key==KEY_DOWN || key==KEY_SCROLL_DOWN || key==KEY_PAGE_DOWN,
                   (key==KEY_PAGE_UP || key==KEY_PAGE_DOWN)?EROWS:
                   (key==KEY_UP || key==KEY_DOWN)?1:3);
        return true;
    case KEY_LEFT: if(ed.pos) ed.pos--;break;
    case KEY_RIGHT: if(ed.pos<ed.len) ed.pos++;break;
    case KEY_HOME: ed.pos=e_start(ed.pos);break;
    case KEY_END: ed.pos=e_end(ed.pos);break;
    case KEY_DEL: if(ed.pos<ed.len) e_change(1,0,0);break;
    case '\b': if(ed.pos){ed.pos--;e_change(1,0,0);ed.lastpos++;} break;
    default:
        if(key=='\n' || key=='\t' || (key>=32 && key<=126)) e_change(0,&key,1);
    }
    ed.goal=e_col(ed.pos);return true;
}
static void editor8(struct vga_console *c,const char *cwd,const struct shell_session *s,
                    struct system_config *cfg,const char *arg)
{
    crypto_wipe(&ed,sizeof ed);
    if(!*arg || arg[length(arg)-1]=='/' || !resolve_path(cwd,arg,ed.path))
        print_line(c,"Usage: nano FILE");
    else if(!e_open(s,cfg)) print_line(c,ed.msg?ed.msg:"Editor: protected path or access denied.");
    else{
        vga_live(c);
        for(;;){
            e_draw(c);
            char key=editor_read_key();
            if(!key || !e_key(key,s,cfg)) break;
        }
        vga_overlay(c,0,0,0);
    }
    crypto_wipe(&ed,sizeof ed);
}
'''

NPKG=r'''/* NPKG v1: signed by the enclosing AST catalog. Flat, data-only files.
 * Keep a private copy of the matching catalog and original package in its
 * directory so verification remains possible after an index change. */
typedef struct {
    const uint8_t *data;
    unsigned n;
    const char *leaf;
} NFile;
typedef struct {
    unsigned count;
    NFile file[16];
    char dir[40],receipt[56],text[1100];
} NPlan;

static bool nleaf(const uint8_t *s)
{
    bool stop=false;
    for(unsigned i=0;i<48;i++){
        unsigned ch=s[i];
        if(!ch){stop=true;continue;}
        if(stop) return false;
        if((ch>='a' && ch<='z') || (ch>='A' && ch<='Z') || (ch>='0' && ch<='9')) continue;
        if(!i || (ch!='.' && ch!='_' && ch!='-')) return false;
    }
    return s[0] && stop;
}
static bool nname(const char *s)
{
    if(!s || *s<'a' || *s>'z' || equal(s,"system")) return false;
    for(unsigned i=0;s[i];i++){
        unsigned ch=(uint8_t)s[i];
        if(i>=23 || !((ch>='a' && ch<='z') || (ch>='0' && ch<='9') || ch=='-')) return false;
    }
    return true;
}
static void npaths(NPlan *plan,const char *name)
{
    copy_string(plan->dir,"/apps/");
    copy_string(plan->dir+6,name);
    copy_string(plan->receipt,"/var/lib/packages/npkg-");
    copy_string(plan->receipt+length(plan->receipt),name);
}
static void npath(char *out,const NPlan *plan,const char *leaf)
{
    copy_string(out,plan->dir);
    copy_string(out+length(out),"/");
    copy_string(out+length(out),leaf);
}
static bool nparse(NPlan *plan,const uint8_t *row,const uint8_t *data,unsigned n)
{
    if(n<40 || n>ITEM_MAX || be713(data)!=0x4e504b47 || be713(data+4)!=1 ||
       !crypto_equal(row,data+8,28) || !nname((const char *)row) ||
       !be713(data+32) || !payload_ok(row,data,n)) return false;
    unsigned count=be713(data+36),pos=40;
    if(!count || count>16) return false;
    plan->count=count;
    npaths(plan,(const char *)row);
    copy_string(plan->text,"NPKG v1  ");
    copy_string(plan->text+length(plan->text),plan->dir);
    copy_string(plan->text+length(plan->text),"  revision ");
    unsigned rev=be713(row+24),k=10;
    char version[11]={0};
    do {version[--k]='0'+rev%10;rev/=10;}while(rev);
    copy_string(plan->text+length(plan->text),version+k);
    copy_string(plan->text+length(plan->text),"\n");
    for(unsigned i=0;i<count;i++){
        if(n-pos<84 || !nleaf(data+pos)) return false;
        const char *leaf=(const char *)(data+pos);
        for(unsigned j=0;j<i;j++) if(equal(leaf,plan->file[j].leaf)) return false;
        unsigned size=be713(data+pos+48);
        const uint8_t *hash=data+pos+52;
        pos+=84;
        if(size>n-pos) return false;
        uint8_t actual[32];
        sha713(data+pos,size,actual);
        if(!crypto_equal(hash,actual,32)) return false;
        plan->file[i]=(NFile){data+pos,size,leaf};
        copy_string(plan->text+length(plan->text),leaf);
        copy_string(plan->text+length(plan->text),"\n");
        pos+=size;
    }
    return pos==n;
}
typedef struct { const uint8_t *p;unsigned left;bool ok; } NCompare;
static void ncompare(const void *part,uint32_t len,void *ctx)
{
    NCompare *c=ctx;
    if(!c->ok || len>c->left || !crypto_equal(c->p,part,len)){c->ok=false;return;}
    c->p+=len;c->left-=len;
}
static bool nsame(const char *p,const void *data,unsigned size)
{
    NCompare cmp={data,size,true};
    return nullfs_stream_file(p,ncompare,&cmp) && cmp.ok && !cmp.left;
}
static bool ncreate(const char *p,const void *data,unsigned size)
{
    if(!nullfs_create_entry(p,NULLFS_FILE,0)) return false;
    if(nullfs_write_file(p,data,size) && nsame(p,data,size)) return true;
    (void)nullfs_unlink(p);
    return false;
}
static void ninstall(struct vga_console *c,const uint8_t *row,unsigned indexlen,
                     const uint8_t *data,unsigned len)
{
    NPlan plan;
    if(!nparse(&plan,row,data,len)){fail713(c,"Malformed NPKG or catalog mismatch.");return;}
    struct nullfs_entry file;
    if(nullfs_lookup(plan.receipt,&file) || nullfs_lookup(plan.dir,&file)){
        fail713(c,"Already installed or destination occupied. Nothing replaced.");return;
    }
    uint32_t freeblocks;
    unsigned blocks=2+(len+4091)/4092+(indexlen+4091)/4092;
    for(unsigned i=0;i<plan.count;i++) blocks+=(plan.file[i].n+4091)/4092;
    if(!nullfs_free_count(&freeblocks) || freeblocks<blocks){
        fail713(c,"Insufficient free space for package and verification copy.");return;
    }
    if(!nullfs_create_entry(plan.dir,NULLFS_DIRECTORY,0)){
        fail713(c,"Cannot create package directory.");return;
    }
    char p[88];
    unsigned made=0;
    NFile items[18];
    items[0]=(NFile){index713,indexlen,".catalog"};
    items[1]=(NFile){data,len,".npkg"};
    for(unsigned i=0;i<plan.count;i++) items[2+i]=plan.file[i];
    for(;made<plan.count+2;made++){
        npath(p,&plan,items[made].leaf);
        if(!ncreate(p,items[made].data,items[made].n)) break;
    }
    if(made==plan.count+2 && ncreate(plan.receipt,plan.text,length(plan.text))){
        vga_write(c,"Installed and verified: ");print_line(c,plan.dir);return;
    }
    while(made){
        npath(p,&plan,items[--made].leaf);
        (void)nullfs_unlink(p);
    }
    fail713(c,nullfs_rmdir(plan.dir)?"Install failed; rolled back.":"Partial install. Inspect /apps.");
}
static void nlocal(struct vga_console *c,const char *name,bool remove,const char *cwd)
{
    if(!nname(name)){fail713(c,"Expected a package name.");return;}
    NPlan plan;
    npaths(&plan,name);
    char p[88];
    uint32_t n;
    npath(p,&plan,".catalog");
    if(!nullfs_read_file(p,index713,CAT_MAX,&n) || !catalog_ok(index713,n)){
        fail713(c,"Signed installation catalog missing or invalid.");return;
    }
    const uint8_t *row=0;
    for(unsigned i=8;i<n-256;i+=64)
        if(equal((const char *)(index713+i),name)) row=index713+i;
    npath(p,&plan,".npkg");
    if(!row || !nullfs_read_file(p,bytes713,ITEM_MAX,&n) || !nparse(&plan,row,bytes713,n)
       || !nsame(plan.receipt,plan.text,length(plan.text))){
        fail713(c,"Installed archive or receipt invalid.");return;
    }
    for(unsigned i=0;i<plan.count;i++){
        npath(p,&plan,plan.file[i].leaf);
        if(!nsame(p,plan.file[i].data,plan.file[i].n)){
            vga_write(c,"Changed or missing: ");print_line(c,p);return;
        }
    }
    if(!remove){print_line(c,"Signature and all installed files verified.");return;}
    if(ancestor(plan.dir,cwd)){fail713(c,"Leave the package directory first.");return;}
    struct nullfs_entry dir,entry;
    if(!nullfs_lookup(plan.dir,&dir) || dir.type!=NULLFS_DIRECTORY){
        fail713(c,"Package directory unavailable.");return;
    }
    unsigned total=0;
    for(unsigned i=0;i<NULLFS_ROOT_ENTRIES;i++){
        int rc=nf_slot(dir.first_block,i,&entry);
        if(rc<0){fail713(c,"Directory read failed.");return;}
        if(rc) total++;
    }
    if(total!=plan.count+2){fail713(c,"Extra files found. Not removing.");return;}
    for(unsigned i=0;i<plan.count+2;i++){
        npath(p,&plan,i<plan.count?plan.file[i].leaf:i==plan.count?".npkg":".catalog");
        if(!nullfs_unlink(p)){fail713(c,"Partial removal. Inspect /apps.");return;}
    }
    if(!nullfs_rmdir(plan.dir) || !nullfs_unlink(plan.receipt)){
        fail713(c,"Package cleanup incomplete.");return;
    }
    print_line(c,"Removed verified package.");
}
'''

BUILDER=r'''#!/usr/bin/env python3
"""NPKG v1 data packages. Network byte order.
Header: NPKG + u32 format + 24-byte ASCII name + u32 revision + u32 count.
Repeated: 48-byte flat name + u32 length + 32-byte SHA-256 + file content.
Names are NUL-padded. The signed AST catalog authenticates the complete archive.
No scripts, paths, attributes, compressed data, or executable entries in v1.

  python3 tools/npkg.py build guide 1 my-files guide.npkg
  python3 tools/npkg.py inspect guide.npkg
  python3 tools/npkg.py bundle 3 build-8/NullOS.iso guide.npkg

The bundle helper contains the signed catalog and data files, not the signing
key or ISO. Keep the original ISO next to it. Run only trusted helper code.
"""
import argparse, base64, hashlib, re, struct, subprocess, sys
from pathlib import Path
sys.dont_write_bytecode=True
import repo713 as repo

HEADER=struct.Struct(">4sI24sII")
ENTRY=struct.Struct(">48sI32s")
LIMIT=262144

def need(test,msg):
    if not test: raise ValueError(msg)

def valid(name,package):
    if package: return repo.name_ok(name) and name!="system"
    return bool(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.-]{0,46}",name))

def field(raw,package):
    name=raw.rstrip(b"\0").decode("ascii")
    need(valid(name,package),"unsafe name")
    return name

def parse(data):
    need(HEADER.size<=len(data)<=LIMIT,"bad package length")
    magic,v,raw,rev,num=HEADER.unpack_from(data)
    need(magic==b"NPKG" and v==1 and rev and 1<=num<=16,"bad package header")
    name=field(raw,True)
    pos=HEADER.size
    files={}
    for _ in range(num):
        need(len(data)-pos>=ENTRY.size,"short entry")
        key,n,digest=ENTRY.unpack_from(data,pos)
        pos+=ENTRY.size
        key=field(key,False)
        need(key not in files and n<=len(data)-pos,"duplicate file or invalid length")
        files[key]=data[pos:pos+n]
        need(repo.sha(files[key])==digest,"checksum mismatch: "+key)
        pos+=n
    need(pos==len(data),"trailing bytes")
    return name,rev,files

def build(name,revision,files):
    need(valid(name,True) and 0<revision<2**32,"bad name or revision")
    need(1<=len(files)<=16,"expected 1 to 16 files")
    data=bytearray(HEADER.pack(b"NPKG",1,name.encode(),revision,len(files)))
    for key,item in sorted(files.items()):
        need(valid(key,False),"unsupported filename: "+key)
        need(len(data)+ENTRY.size+len(item)<=LIMIT,"package exceeds 256 KiB")
        data+=ENTRY.pack(key.encode(),len(item),repo.sha(item))+item
    return bytes(data)

def source(f):
    need(not f.is_symlink() and f.is_file() and f.stat().st_size<=LIMIT,"invalid input: "+str(f))
    with f.open("rb") as reader: data=reader.read(LIMIT+1)
    need(len(data)<=LIMIT,"file too large")
    return data

def bundle(serial,iso,packages):
    need(2<=serial<2**32,"use a higher release number")
    need(iso.is_file() and iso.suffix.lower()==".iso" and 32774<=iso.stat().st_size<=repo.ISO_MAX,
         "expected a built NullOS ISO")
    need(re.fullmatch("[a-zA-Z0-9_.-]{1,100}",iso.name),"use a simple ISO filename")
    need(repo.KEY.is_file(),"original 7.13 signing key required; do not generate a replacement")
    output=iso.parent/("NullRepo-"+str(serial)+".py")
    need(not output.exists(),"output exists; use a new release number")
    data={"hello":repo.HELLO}
    revisions={"hello":serial}
    for path in packages:
        item=source(path)
        name,rev,_=parse(item)
        need(name not in data and len(data)<15,"name collision or too many packages")
        data[name]=item
        revisions[name]=rev
    msg=b"NUL7"+struct.pack(">I",serial)
    for name,item in data.items():
        msg+=repo.ROW.pack(name.encode(),revisions[name],len(item),repo.sha(item))
    image=iso.read_bytes()
    need(image[32769:32774]==b"CD001","bad ISO")
    msg+=repo.ROW.pack(b"system",serial,len(image),repo.sha(image))
    sig=subprocess.check_output(["openssl","dgst","-sha256","-sign",repo.KEY],input=msg)
    repo.parse(msg+sig)
    src=Path(repo.__file__).read_text()
    prev=base64.b64encode(repo.DEMO).decode()
    need(src.count(prev)==1 and src.count("LOCAL_ISO=None")==1 and "EXTRA8={}" in src,
         "expected Chapter 8 relay template")
    extra={k+".bin":base64.b64encode(v).decode() for k,v in data.items() if k!="hello"}
    src=src.replace(prev,base64.b64encode(msg+sig).decode()).replace("LOCAL_ISO=None","LOCAL_ISO="+repr(iso.name))
    src=src.replace("EXTRA8={}","EXTRA8="+repr(extra))
    compile(src,str(output),"exec")
    with output.open("x") as f: f.write(src)
    print("Signed catalog",serial,"with",", ".join(data))
    print("Copy to Windows:",output,"and",iso)
    print("ISO SHA-256:",repo.sha(image).hex())

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=p.add_subparsers(required=True,dest="op")
    b=sub.add_parser("build")
    b.add_argument("name");b.add_argument("revision",type=int)
    b.add_argument("directory",type=Path);b.add_argument("output",type=Path)
    sub.add_parser("inspect").add_argument("file",type=Path)
    u=sub.add_parser("bundle")
    u.add_argument("serial",type=int);u.add_argument("iso",type=Path)
    u.add_argument("packages",type=Path,nargs="+")
    a=p.parse_args()
    if a.op=="bundle": return bundle(a.serial,a.iso,a.packages)
    if a.op=="build":
        need(a.directory.is_dir() and not a.directory.is_symlink(),"use a plain directory")
        paths=list(a.directory.iterdir())
        need(1<=len(paths)<=16,"expected 1 to 16 files")
        data=build(a.name,a.revision,{x.name:source(x) for x in paths})
        with a.output.open("xb") as f: f.write(data)
    else: data=source(a.file)
    name,rev,files=parse(data)
    print(name,"revision",rev,"archive bytes",len(data))
    for k,v in files.items(): print("%8d  %s"%(len(v),k))
    print("SHA-256:",hashlib.sha256(data).hexdigest())
if __name__=="__main__":
    try: main()
    except (OSError,ValueError,subprocess.CalledProcessError) as e: sys.exit("npkg: "+str(e))
'''

TEST=r'''#define NULLOS_77_TEST 1
#include <assert.h>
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
static char log713[2048];
static unsigned pos;
void vga_putc(struct vga_console *c,char x){
    (void)c;assert(pos<2047);log713[pos++]=x;log713[pos]=0;
}
void vga_write(struct vga_console *c,const char *text){while(*text)vga_putc(c,*text++);}
static unsigned busy,count713,broken;
static uint8_t cat[CAT_MAX],item[ITEM_MAX];
static unsigned catsz,itemsz;
unsigned socket_count(void){return busy;}
void socket_pump(void){}
void socket_close(unsigned slot){assert(!slot);busy=0;}
bool socket_done(unsigned slot,unsigned *n,const char **err){
    assert(!slot);*n=count713;*err=0;return true;
}
const char *socket_start(unsigned slot,IP ip,uint16_t port,const uint8_t *q,
                         unsigned n,uint8_t *out,unsigned cap){
    assert(!busy && !slot && ip==HOST713 && port==PORT713);
    busy=1;
    bool index=n==6 && !memcmp(q,"INDEX\n",6);
    assert(index || (n==10 && !memcmp(q,"GET guide\n",10)));
    unsigned size=index?catsz:itemsz;
    assert(size+4<=cap);
    count713=size+4;
    out[0]=size>>24;out[1]=size>>16;out[2]=size>>8;out[3]=size;
    memcpy(out+4,index?cat:item,size);
    if(broken==1) out[count713-1]^=1;
    if(broken==2) count713--;
    return 0;
}
static void check713(unsigned uid,char *cmd,const char *args,const char *message){
    char buf[80];strcpy(buf,args);
    pos=0;log713[0]=0;
    assert(repo713(NULL,uid,cmd,buf));
    if(!strstr(log713,message)){puts(log713);fprintf(stderr,"Expected: %s\n",message);assert(0);}
    assert(!busy);
}
static unsigned load713(const char *path,uint8_t *out,unsigned cap){
    FILE *file=fopen(path,"rb");assert(file);
    unsigned len=fread(out,1,cap,file);fclose(file);return len;
}
static const char *keys8;
static unsigned frames8;
void vga_overlay(const struct vga_console *c,const uint16_t *pixels,unsigned y,unsigned x){
    (void)c;assert(y<25 && x<80);
    if(pixels) frames8++;
}
void vga_live(struct vga_console *c){(void)c;}
char editor_read_key(void){
    char k=*keys8;
    if(k) keys8++;
    return k;
}
static void type8(const struct shell_session *ses,struct system_config *cfg,const char *file,const char *keys){
    keys8=keys;
    struct vga_console v={0};
    editor8(&v,ses->home,ses,cfg,file);
    assert(!*keys8);
    assert(!ed.len && !ed.clips && !ed.buf[0]);
}
int main(int argc,char **argv){
    assert(argc==4);disk=fopen(argv[1],"r+b");assert(disk);
    catsz=load713(argv[2],cat,CAT_MAX);itemsz=load713(argv[3],item,ITEM_MAX);
    assert(nullfs_mount() && nullfs_directory_init() && rootfs_init());
    struct shell_session admin={.home="/root"},user={.uid=1001,.name="dev",.home="/home/dev"};
    struct system_config cfg;
    assert(config_init(&cfg));
    assert(nullfs_create_entry(user.home,NULLFS_DIRECTORY,0));
    unsigned mode=0700,uid=user.uid;
    assert(nf_attr(user.home,&mode,&uid,true));
    type8(&user,&cfg,"note","ac\007b\020\nsecond\017\030");
    assert(nsame("/home/dev/note","abc\nsecond",10));
    assert(nf_attr("/home/dev/note",&mode,&uid,false) && uid==1001 && mode==0600);
    type8(&user,&cfg,"note","\013\025\027second\n\020!\032\030y");
    assert(nsame("/home/dev/note","abc\nsecond",10));
    type8(&user,&cfg,"note","discard\030n");
    assert(nsame("/home/dev/note","abc\nsecond",10));
    type8(&user,&cfg,"note","unsaved");
    assert(nsame("/home/dev/note","abc\nsecond",10));
    unsigned before=frames8;
    type8(&user,&cfg,"../../etc/nullos.conf","");
    type8(&user,&cfg,"../../root/secret","");
    type8(&admin,&cfg,"/root/.account","");
    assert(before && frames8==before);
    type8(&admin,&cfg,CONFIG_PATH,"!\017\030n");
    assert(config_load(&cfg) && !strcmp(cfg.hostname,"nullos"));
    type8(&admin,&cfg,CONFIG_PATH,"\013\013hostname=lab-8\nclock=12\023\030");
    assert(!strcmp(cfg.hostname,"lab-8") && !cfg.clock_24h);
    assert(config_load(&cfg) && !strcmp(cfg.hostname,"lab-8") && !cfg.clock_24h);
    puts("PASS: editor, permissions, exit/discard, timeout, settings validation and readback");
    check713(0,"update","","verified");
    check713(1001,"pkg","install guide","Root required");
    broken=1;check713(0,"pkg","install guide","checksum mismatch");broken=0;
    check713(0,"pkg","install guide","Installed and verified");
    check713(0,"pkg","install guide","Nothing replaced");
    assert(nullfs_mount() && nullfs_directory_init());
    assert(nsame("/apps/guide/start.txt","hello",5));
    pos=0; nlocal(NULL,"guide",false,"/");assert(strstr(log713,"all installed files verified"));
    assert(nullfs_write_file("/apps/guide/start.txt","changed",7));
    pos=0; nlocal(NULL,"guide",true,"/");assert(strstr(log713,"Changed or missing"));
    assert(nullfs_write_file("/apps/guide/start.txt","hello",5));
    pos=0; nlocal(NULL,"guide",true,"/apps/guide");assert(strstr(log713,"Leave the package"));
    pos=0; nlocal(NULL,"guide",true,"/");assert(strstr(log713,"Removed verified"));
    struct nullfs_entry e;
    assert(!nullfs_lookup("/apps/guide",&e) && !nullfs_lookup("/var/lib/packages/npkg-guide",&e));
    NPlan plan;
    uint8_t row[64];memcpy(row,cat+72,64);
    assert(nparse(&plan,row,item,itemsz));
    memcpy(item+40,"../bad",6);sha713(item,itemsz,row+32);
    assert(!nparse(&plan,row,item,itemsz));
    assert(!nparse(&plan,row,item,itemsz-1));
    puts("PASS: signed multi-file package, tamper, no-clobber, remount, modify guard, remove, bad names");
    fclose(disk);
    return 0;
}
'''

KEYTEST=r'''#include <assert.h>
#include <stdio.h>
#include "kernel/drivers/keyboard.c"
int main(void){
    char ch=0;
    decode(0x1d);decode(0x18);decode(0x98);decode(0x9d);
    assert(keyboard_pop(&ch) && ch==15);
    decode(0xe0);decode(0x1d);decode(0x2d);decode(0xe0);decode(0x9d);
    assert(keyboard_pop(&ch) && ch==24);
    decode(0xe0);decode(0x4b);assert(keyboard_pop(&ch) && ch==KEY_LEFT);
    decode(0x2a);decode(0xe0);decode(0x48);decode(0xaa);
    assert(keyboard_pop(&ch) && ch==KEY_PAGE_UP);
    decode(0x1e);assert(keyboard_pop(&ch) && ch=='a' && !keyboard_pop(&ch));
    puts("PASS: PS/2 scancodes, left/right Ctrl, arrows, old scrolling");
}
'''

if __name__=='__main__':
    try: main(sys.argv[1:])
    except (OSError,ValueError,subprocess.CalledProcessError,subprocess.TimeoutExpired) as e:
        stop('Chapter 8 stopped: '+str(e))

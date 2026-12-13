/* NullEdit: terminal application in shell context. No libc or extra heap. */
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

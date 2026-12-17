/* Single-shell updater. All signatures, package conflicts, dependencies and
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
#ifndef NULLOS_77_TEST
#include "../drivers/boot11.h"
#endif
#include "history12.inc"
#include "boot11.inc"
#ifdef NULLOS_77_TEST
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
#endif
#define TEMP10 "/var/lib/.ast-next"
#define BACK10 "/var/lib/.ast-last"
static bool connect10(void)
{
    struct vga_console *c=tx85.c;
    if(exists85(TEMP10) || exists85(BACK10))
        return bad85("Index recovery needed: inspect /var/lib/.ast-next and .ast-last.");
    unsigned n;
#ifdef NULLOS_77_TEST
    uint8_t code;
    if(!fetch713(c,"U SOURCE\n",160,&n,false)) return bad85("Missing simulated source.");
    for(unsigned i=0;i<n;i++){
        uint8_t ch=bytes713[4+i];
        up10.source[i]=ch>=32 && ch<=126 && ch!=39?(char)ch:'?';
    }
    up10.source[n]=0;
    vga_write(c,up10.login?"Checking catalog: ":"Checking release: ");print_line(c,up10.source);
    if(!rpc10("START",&code)) return false;
    for(unsigned i=0;code=='W';i++){
        if(i>=(up10.login?15u:600u)) return bad85("Refresh pending. Retry ast update later.");
        if(!rpc10("STATE",&code)) return false;
    }
    if(code!='R') return bad85("Fetch failed. Keeping the previous release.");
#endif
    if(!fetch713(c,"INDEX\n",CAT_MAX,&n,false)) return false;
#ifndef NULLOS_77_TEST
    copy_string(up10.source,origin12());
    vga_write(c,"HTTPS: ");print_line(c,up10.source);
#endif
    const uint8_t *p=bytes713+4;
    if(!catalog_ok(p,n)) return bad85("Catalog signature rejected.");
    up10.serial=be713(p+4);
#if defined(NULLOS_BUILD_SERIAL) && NULLOS_BUILD_SERIAL
    if(up10.serial<NULLOS_BUILD_SERIAL)return bad85("Catalog older than running kernel.");
#endif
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
    {
        for(unsigned at=8;at<tx85.indexlen-256;at+=64){
            const uint8_t *r=index713+at;
            const char *name=(const char *)r;
            if(equal(name,"system")) continue;
#ifndef NULLOS_77_TEST
            /* Raw files remain available to explicit package commands. */
            if(!record141((at-8)/64)[85]){other++;continue;}
#endif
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
#ifndef NULLOS_77_TEST
        if(boot_vdi11()){
            up10.mode='V';
        }else{
            up10.mode='O';
            print_line(c,"Optical boot: package updates only. Boot the VDI for kernel staging.");
        }
#else
        {
        uint8_t code;
        if(!rpc10("CHECK",&code)) return false;
        if(code!='S' && code!='P' && code!='C') return bad85("Host ISO plan mismatch.");
        up10.mode=code;
        }
#endif
    }
    metric(c,"Release: ",up10.serial);
    if(other) metric(c,"Legacy or raw items left unmanaged: ",other);
    if(up10.refresh || tx85.used || up10.mode=='P' || up10.mode=='V') print_line(c,"Files to update:");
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
    if(up10.mode=='V') print_line(c,"  CHECK   system.bin -> inactive VDI slot if changed");
#ifdef NULLOS_77_TEST
    if(up10.mode=='P') print_line(c,"  STAGE   system.bin -> NullOS-staged/ (host ISO)");
#endif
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
    if(up10.mode=='V') copy_string(image,"VDI - kernel check after package commit");
    else if(up10.mode=='O') copy_string(image,"Optical boot - packages only");
#ifdef NULLOS_77_TEST
    else if(up10.mode=='P'){
        copy_string(image,"Updating ISO (host staging) - ");
        str85(image+length(image),up10.iso);append85(image,"% done");
    }
    else if(up10.mode=='C') copy_string(image,"ISO - unchanged on host");
    else if(up10.mode=='S') copy_string(image,"ISO - already staged on host");
#endif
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
#ifdef NULLOS_77_TEST
    if(up10.mode=='P' && up10.iso<100){
        uint8_t p;
        if(!rpc10("ISO",&p) || p>100 || p<old) return false;
        up10.iso=p;
    }
#endif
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
        tag10(c,true,"Signed catalog and packages already current.");
        return true;
    }
    vga_putc(c,'\n');up10.lines=true;draw10();
    tx85.progress=advance10;
    for(unsigned i=0;i<tx85.used;i++)
        if(!stage85(&tx85.nodes[tx85.order[i]])) goto abort;
    if(up10.received!=up10.total) goto abort;
#ifdef NULLOS_77_TEST
    for(unsigned i=0;up10.mode=='P' && up10.iso<100;i++)
        if(i>=520 || !advance10(0)) goto abort;
#endif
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
#ifdef NULLOS_77_TEST
    if(up10.mode=='P') tag10(c,true,"ISO verified and staged on host. Running image unchanged.");
    if(up10.mode=='S') tag10(c,true,"Host ISO already staged.");
    if(up10.mode=='C') tag10(c,true,"Host ISO unchanged.");
#endif
    if(!clean) print_line(c,"[ WARN ] Update live. Previous staging files need cleanup.");
    metric(c,"Application files written: ",up10.files);
    return true;
abort:
    finish10();
#ifdef NULLOS_77_TEST
    if(up10.mode=='P'){
        if(up10.iso!=100){uint8_t code;(void)rpc10("CANCEL",&code);}
        else print_line(c,"[ WARN ] The verified host ISO remains staged; it was not activated.");
    }
#endif
    return undo85();
}
static void update10(struct vga_console *c,const char *cwd,bool preview,bool login)
{
    crypto_wipe(&tx85,sizeof tx85);tx85.c=c;tx85.cwd=cwd;
    crypto_wipe(&up10,sizeof up10);up10.login=login;
    bool ok=connect10();
    if(login){
        if(!ok){tag10(c,false,"Release check unavailable. No changes.");return;}
        if(up10.refresh){
            vga_write(c,"Release ");number(c,up10.serial);print_line(c," available. Run ast update.");
        }else print_line(c,"Signed release index is current.");
#ifndef NULLOS_77_TEST
        if(!up10.refresh && boot_vdi11()){
            Boot11 b;
            if(boot_info11(&b) && b.revision[b.running]<up10.serial)
                print_line(c,"Kernel slot predates index. Check ast boot before staging.");
        }
#endif
        return;
    }
#ifndef NULLOS_77_TEST
    f141.preview=preview;
    if(ok && !preview && up10.refresh)prune141();
#endif
    ok=ok && plan10() && (preview || apply10());
#ifndef NULLOS_77_TEST
    release141();f141.preview=false;
#endif
    finish10();tx85.progress=0;
    if(!ok) tag10(c,false,"Update stopped. Check messages above.");
    else if(preview) print_line(c,"Preview only. No packages or ISO written.");
#ifndef NULLOS_77_TEST
    else if(up10.mode=='V'){
        Boot11 b;
        if(!tx85.used && !up10.refresh && boot_info11(&b) &&
           b.revision[b.running]==up10.serial) return;
        stage11(c,true);
    }
    else if(tx85.used || up10.refresh)history12(c,up10.serial,"packages checked");
    if(!ok && !preview && up10.serial)history12(c,up10.serial,"update failed");
#endif
}
void ast_login10(struct vga_console *c)
{
    if(!net4.up || !net4.lease.ip){
        print_line(c,"Update check deferred: offline. Try ast update --check.");return;
    }
    update10(c,"/root",false,true);
}

/* The VirtualBox relay is a transport, not the signing authority.
 * No commands from the relay or package payload are ever executed. */
#include "../security/release.h"
#define INDEX713 "/var/lib/ast-index"
#define HOST713 0x0a000202u
#define PORT713 4713
static uint8_t index713[CAT_MAX] __attribute__((section(".data")))={0};
static uint8_t bytes713[ITEM_MAX+4] __attribute__((section(".data")))={0};

static bool fail713(struct vga_console *c,const char *why)
{
    vga_write(c,"ast: ");print_line(c,why);
    return false;
}
#include "direct12.inc"
static bool fetch713(struct vga_console *c,const char *request,unsigned limit,
                     unsigned *size,bool progress)
{
#ifndef NULLOS_77_TEST
    if(!helper12 && (equal(request,"INDEX\n") || request[0]=='B' ||
       (request[0]=='G' && request[1]=='E' && request[2]=='T' && request[3]==' ')))
        return direct12(c,request,limit,size,progress);
#endif
    if(socket_count()) return fail713(c,"TCP clients busy.");
    const char *err=socket_start(0,HOST713,PORT713,(const uint8_t *)request,
                                  length(request),bytes713,limit+4);
    if(err) return fail713(c,err);
    unsigned received=0,next=25;
    if(progress) print_line(c,"Download: 0%");
    for(;;){
        socket_pump();
        bool done=socket_done(0,&received,&err);
        if(received>=4 && progress){
            unsigned total=be713(bytes713);
            if(!total || total>limit){err="Relay refused request or invalid length.";break;}
            while(next<100 && (received-4)*100>=total*next){
                number(c,next);print_line(c,"%");next+=25;
            }
        }
        if(done) break;
#ifndef NULLOS_77_TEST
        __asm__ volatile("hlt" ::: "memory");
#endif
    }
    socket_close(0);
    if(err) return fail713(c,err);
    if(received<=4 || received-4!=be713(bytes713))
        return fail713(c,"Relay denied request or incomplete response. Check host log.");
    *size=received-4;
    return true;
}
static void parallel713(struct vga_console *c)
{
    if(socket_count()){fail713(c,"TCP clients busy.");return;}
    uint8_t buf[INET_CLIENTS][8];
    unsigned open=0;
    const char *why=0;
    for(;open<INET_CLIENTS;open++){
        why=socket_start(open,HOST713,PORT713,(const uint8_t *)"PING\n",5,buf[open],8);
        if(why) break;
    }
    while(!why){
        socket_pump();
        unsigned done=0;
        for(unsigned i=0;i<open;i++){
            unsigned n;
            if(!socket_done(i,&n,&why)) continue;
            if(why) break;
            if(n!=8 || be713(buf[i])!=4 || be713(buf[i]+4)!=0x504f4e47){
                why="Invalid relay reply.";break;
            }
            ++done;
        }
        if(why || done==open) break;
#ifndef NULLOS_77_TEST
        __asm__ volatile("hlt" ::: "memory");
#endif
    }
    while(open) socket_close(--open);
    if(why) fail713(c,why);
    else print_line(c,"3/3 TCP clients received PONG.");
}
static bool store713(struct vga_console *c,const char *path,const void *data,unsigned size)
{
    struct nullfs_entry e;
    if(nullfs_lookup(path,&e)){
        if(e.type!=NULLFS_FILE) return fail713(c,"Destination is not a file.");
    }else if(!nullfs_create_entry(path,NULLFS_FILE,0))
        return fail713(c,"Cannot create NullFS file.");
    if(!nullfs_write_file(path,data,size)) return fail713(c,"NullFS write failed.");
    return true;
}
static bool catalog713(struct vga_console *c,unsigned *end,bool refresh)
{
    struct nullfs_entry e;
    uint32_t n=0;
    if(nullfs_lookup(INDEX713,&e)){
        if(!nullfs_read_file(INDEX713,index713,CAT_MAX,&n) || !catalog_ok(index713,n))
            return fail713(c,"Broken catalog. Restore the saved index from backup.");
    }
    if(refresh){
        unsigned len;
        if(!fetch713(c,"INDEX\n",CAT_MAX,&len,false)) return false;
        uint8_t *b=bytes713+4;
        if(!catalog_ok(b,len)) return fail713(c,"Invalid catalog or signature.");
        unsigned serial=be713(b+4);
#if defined(NULLOS_BUILD_SERIAL) && NULLOS_BUILD_SERIAL
        if(serial<NULLOS_BUILD_SERIAL)return fail713(c,"Catalog older than running kernel.");
#endif
        if(n && (serial<be713(index713+4) || (serial==be713(index713+4) &&
           (n!=len || !crypto_equal(b,index713,len)))))
            return fail713(c,"Rollback or conflicting release rejected.");
        if(!n || serial!=be713(index713+4)){
            if(!store713(c,INDEX713,b,len)) return false;
            if(!nullfs_read_file(INDEX713,index713,CAT_MAX,&n) ||
               n!=len || !crypto_equal(index713,b,n)) return fail713(c,"Catalog readback failed.");
        }
        metric(c,"Signed catalog verified. Release: ",serial);
    }
    if(!n) return fail713(c,"Run ast update first.");
    *end=n-256;
    return true;
}
#include "npkg.inc"
static char cwd85[SHELL_PATH_CAPACITY] __attribute__((section(".data")))="/";
static void package713(struct vga_console *c,const char *name,bool install,bool search,bool iso)
{
    unsigned end;
    if(!catalog713(c,&end,iso)) return;
    unsigned matches=0;
    for(unsigned i=8;i<end;i+=64){
        const uint8_t *row=index713+i;
        const char *item=(const char *)row;
        if(equal(item,"system")!=iso || ((*name || !search) && !equal(item,name))) continue;
        ++matches;
        vga_write(c,item);vga_write(c,"  v");number(c,be713(row+24));
        metric(c,"  index object bytes: ",be713(row+28));
        if(iso){
            print_line(c,"Verified catalog entry. Host staging arguments:");
            vga_write(c,"stage ");number(c,be713(index713+4));vga_putc(c,' ');
            for(unsigned j=0;j<32;j++) net_hex(c,row[32+j],2);
            print_line(c,"\nUse the same source on the host. No disk changed by staging.");
            return;
        }
        if(search) continue;
        char req[32]="GET ";
        copy_string(req+4,item);copy_string(req+length(req),"\n");
        unsigned n;
        if(!fetch713(c,req,be713(row+28),&n,true)) return;
        if(!payload_ok(row,bytes713+4,n)){fail713(c,"Package checksum mismatch.");return;}
        print_line(c,"100%  SHA-256 verified.");
        if(is285(bytes713+4,n)){
            if(install) (void)plan85(c,cwd85,row,end+256,bytes713+4,n,false);
            else print_line(c,"NPKG2 manifest only. Use ast install NAME to stream files.");
            return;
        }
        if(install && n>=4 && be713(bytes713+4)==0x4e504b47){
            ninstall(c,row,end+256,bytes713+4,n);
            return;
        }
        char path[64];
        copy_string(path,install?"/usr/share/ast-":"/var/cache/ast-");
        copy_string(path+length(path),item);
        if(!store713(c,path,bytes713+4,n)) return;
        uint32_t count;
        if(!nullfs_read_file(path,bytes713,ITEM_MAX,&count) || !payload_ok(row,bytes713,count)){
            fail713(c,"Package readback failed.");return;
        }
        print_line(c,path);
        if(install){
            char meta[64]="/var/lib/packages/ast-";
            copy_string(meta+length(meta),item);
            char text[108]="Signed data: ";
            copy_string(text+length(text),path);
            copy_string(text+length(text),"\nVersion: ");
            unsigned v=be713(row+24),k=length(text),j=k;
            do {text[j++]=(char)('0'+v%10);v/=10;} while(v);
            for(unsigned t=0;t<(j-k)/2;t++){
                char x=text[k+t];text[k+t]=text[j-1-t];text[j-1-t]=x;
            }
            text[j++]='\n';
            if(!store713(c,meta,text,j)){
                print_line(c,"Data saved but record failed. Retry install.");return;
            }
            print_line(c,"Data package installed.");
        }
        return;
    }
    if(!matches) print_line(c,iso?"No system ISO in this release.":"No matching data package.");
}
static bool repo713(struct vga_console *c,unsigned uid,char *cmd,char *args)
{
    bool pkg=equal(cmd,"pkg"),net=equal(cmd,"net"),search=false,install=false;
    if(pkg){
        unsigned k=0;
        while(args[k] && !space(args[k])) k++;
        if(k!=6 && k!=7) return false;
        char token[8]={0};
        for(unsigned i=0;i<k;i++) token[i]=args[i];
        search=equal(token,"search");install=equal(token,"install");
        if(!search && !install) return false;
        args=split(args);
    }else if(net){
        if(equal(args,"sockets")){metric(c,"TCP clients in use (max 3): ",socket_count());return true;}
        if(!equal(args,"parallel")) return false;
    }else if(!equal(cmd,"update") && !equal(cmd,"upgrade") &&
             !equal(cmd,"get") && !equal(cmd,"https")) return false;
    if(uid){fail713(c,"Root required.");return true;}
    unsigned n;
    if(net) parallel713(c);
    else if(pkg || equal(cmd,"get")) package713(c,args,install,search,false);
    else if(*args) fail713(c,"Unexpected arguments.");
    else if(equal(cmd,"update")) (void)catalog713(c,&n,true);
    else if(equal(cmd,"upgrade")) package713(c,"system",false,false,true);
#ifndef NULLOS_77_TEST
    else if(equal(cmd,"https")){
        if(fetch713(c,"INDEX\n",CAT_MAX,&n,false)){
            if(catalog_ok(bytes713+4,n)){
                print_line(c,"TLS 1.2, hostname and catalog signature verified.");
                print_line(c,origin12());metric(c,"Release: ",be713(bytes713+8));
            }else fail713(c,"Untrusted catalog.");
        }
    }
#endif
    else if(fetch713(c,"TLS\n",3,&n,false)){
        if(n==3 && crypto_equal(bytes713+4,(const uint8_t *)"TLS",3))
            print_line(c,"Host reports TLS certificate and hostname verified.");
        else fail713(c,"Invalid relay response.");
    }
    return true;
}

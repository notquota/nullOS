/* Only direct HTTPS in the bootable kernel. */
#include "../security/release.h"
#define INDEX713 "/var/lib/ast-index"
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
#ifdef NULLOS_77_TEST
    /* Legacy transaction tests supply a local, disk-backed fixture. */
    extern bool fixture144(const char *,uint8_t *,unsigned,unsigned *);
    (void)progress;
    return fixture144(request,bytes713,limit,size) || fail713(c,"Fixture read failed.");
#else
    return direct12(c,request,limit,size,progress);
#endif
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
            print_line(c,"Verified system ISO. Run ast update --plan, then ast update on a VDI.");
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
        if(!equal(args,"check") && !equal(args,"parallel")) return false;
    }else if(!equal(cmd,"update") && !equal(cmd,"upgrade") &&
             !equal(cmd,"get") && !equal(cmd,"https")) return false;
    if(uid){fail713(c,"Root required.");return true;}
    unsigned n;
    if(pkg || equal(cmd,"get")) package713(c,args,install,search,false);
    else if(*args && !net) fail713(c,"Unexpected arguments.");
    else if(equal(cmd,"update")) (void)catalog713(c,&n,true);
    else if(equal(cmd,"upgrade")) package713(c,"system",false,false,true);
#ifndef NULLOS_77_TEST
    else if(net || equal(cmd,"https")){
        if(fetch713(c,"INDEX\n",CAT_MAX,&n,false)){
            if(catalog_ok(bytes713+4,n)){
                print_line(c,"TLS 1.2, hostname and catalog signature verified.");
                print_line(c,origin12());metric(c,"Release: ",be713(bytes713+8));
            }else fail713(c,"Untrusted catalog.");
        }
    }
#endif
    return true;
}

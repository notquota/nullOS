#ifndef DIRECT12
#define NULLOS_77_TEST 1
#endif
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "kernel/shell/commands.c"
#include "kernel/drivers/ata.h"
#include "kernel/fs/rootfs.h"
static FILE *disk;
static bool readonly12;
uint32_t ata_sector_count(void){return
#ifdef TEST143
    160*2048;
#else
    96*2048;
#endif
}
bool ata_read_sector(uint32_t lba,void *out){
    assert(lba>=ATA_FS_START && lba<ata_sector_count());
    return !fseek(disk,lba*512L,SEEK_SET) && fread(out,512,1,disk)==1;
}
bool ata_write_sector(uint32_t lba,const void *in){
    assert(!readonly12);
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
#ifdef DIRECT12
    abort(); /* No relay allowed during the HTTPS integration test. */
#endif
    assert(!busy && !slot && ip==0 && port==0);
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
#ifdef NULLOS_77_TEST
bool fixture144(const char *request,uint8_t *buf,unsigned limit,unsigned *size){
    unsigned got;
    const char *err=socket_start(0,0,0,(const uint8_t*)request,length(request),buf,limit+4);
    if(err)return false;
    bool ok=socket_done(0,&got,&err) && !err && got>=5 && got-4==be713(buf);
    socket_close(0);
    if(ok)*size=got-4;
    return ok;
}
#endif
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
    readonly12=dry||login;update10(&console,"/root",dry,login);readonly12=false;
    if(!strstr(log713,want)){fprintf(stderr,"Wanted %s: %s\n",want,log713);abort();}
    if(strstr(log713,"[FAILED]"))assert(!strstr(log713,"[  OK  ]"));
    assert(!busy);
}
#ifdef TEST143
#include "checks143.inc"
#elif !defined(DIRECT12)
int main(void){
    disk=fopen("scratch.img","r+b");assert(disk);
    assert(nullfs_mount() && nullfs_directory_init());nf_load();assert(rootfs_init());
    check(10,true,false,"Preview only.");
    assert(!exists85(INDEX713) && !exists85("/apps/manual") && !draws);
    check(10,false,true,"Release 10 available");
    assert(!exists85(INDEX713) && !exists85("/apps/gitmini") && !exists85("/apps/manual"));
    check(10,false,false,"Installed manual");
    assert(nsame("/apps/manual/readme","10",2) && draws>1);
    assert(!exists85(TEMP10) && !exists85(BACK10));
    check(10,false,true,"index is current");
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

#else
void net_poll(void){}
bool boot_vdi11(void){return false;}
static bool valid_slots,flush_ok;
static unsigned resets,flushes;
static Boot11 simulated;
bool boot_info11(Boot11 *b){*b=simulated;return valid_slots;}
bool ata_sync12(void){flushes++;return flush_ok;}
bool power12(bool reboot){assert(reboot && flush_ok);resets++;return false;}
const char *boot_stage11(const uint8_t *p,unsigned n,pull11 pull,progress11 show,void *ctx,bool *pending){
    (void)p;(void)n;(void)pull;(void)show;(void)ctx;(void)pending;abort();
}
bool pmm_run11(unsigned count,uint64_t *addr){
    *addr=(uintptr_t)malloc(4096ull*count);return *addr!=0;
}
static unsigned freed141;
bool pmm_free_page(uint64_t address){
    if(!freed141++)free((void*)(uintptr_t)address);
    if(freed141==f141.pages)freed141=0;
    return true;
}
void set_port12(int);
int main(int argc,char **argv){
    assert(argc==2);set_port12(atoi(argv[1]));
    disk=fopen("direct.img","r+b");assert(disk);
    assert(nullfs_mount() && nullfs_directory_init());nf_load();assert(rootfs_init());
    check(10,false,true,"Release 10 available");
    check(10,true,false,"Preview only.");
    assert(!exists85(INDEX713) && !exists85("/apps/manual"));
    check(10,false,false,"Installed manual");
    assert(nsame("/apps/manual/readme","10",2) && draws>1);
    assert(exists85(HISTORY12) && exists85("/apps/gitmini"));
    assert(exists85("/apps/gitrefs/HEAD"));
    clearLog();readonly12=true;
    gitView144(&console,"HEAD",true);
    assert(strstr(log713,"Signed release snapshot: 10"));
    gitView144(&console,"files",false);
    assert(strstr(log713,"manual.bin") && strstr(log713,"system.bin"));
    gitView144(&console,"log",false);
    assert(strstr(log713,"NullOS release 10"));
    gitFetch144(&console,"/root");
    assert(strstr(log713,"Fetched release snapshot 10"));
    assert(repo713(&console,0,"net","check"));
    assert(strstr(log713,"hostname and catalog signature verified"));
    readonly12=false;
    char path142[104],cmd142[128],a142[]="-1 file.py",b142[]="-2 file.py";
    assert(locate142("tool",path142)==1 && equal(path142,"/apps/gitmini/tool"));
    assert(locate142("../tool",path142)==0);
    assert(equal(python142("file.py",cmd142),"file.py") && equal(cmd142,"/apps/npy/python2 --file "));
    assert(equal(python142(a142,cmd142),"file.py") && equal(cmd142,"/apps/npy/python1 --file "));
    assert(equal(python142(b142,cmd142),"file.py") && equal(cmd142,"/apps/npy/python2 --file "));
    assert(!python142("-3 file.py",cmd142));
    check(10,false,true,"index is current");
    assert(exists85(CACHE141 "Null-Any_name.141.bundle"));
    check(10,true,false,"Preview only.");
    clearLog();readonly12=true; update10(&console,"/root",false,false); readonly12=false;
    assert(strstr(log713,"already current"));
    unsigned n;
    assert(!https12_get("index-bad",bytes713,MAP141,&n));
    assert(!feed_signature141(bytes713,n));
    assert(!name141("null-1.bundle") && !name141("Null-../x.bundle") && !name141("Null-1.bin"));
    assert(nullfs_read_file(INDEX713,index713,CAT_MAX,&n));
    unsigned size=842774;
    for(unsigned off=0;off<size;off+=65536){
        unsigned part=size-off>65536?65536:size-off;
        assert(fetch11(&console,10,off/65536,bytes713,part));
        if(off)assert(bytes713[0]==10);
    }
    assert(exists85(CACHE141 "Null-system-10.bundle"));
    assert(!index141());
    assert(!load141(0));
    f141.data[f141.len]^=1;assert(!valid141(record141(0)));release141();
    assert(!https12_get("next-index",f141.map,MAP141,&n));
    assert(feed_signature141(f141.map,n));
    prune141();
    assert(!exists85(CACHE141 "Null-system-10.bundle"));
    assert(!exists85(CACHE141 "Null-Any_name.141.bundle"));
    assert(!https12_get("fail-index",bytes713,MAP141,&n));
    check(10,true,false,"Rejected update listing signature.");
    readonly12=true;
    clearLog();
    gitFetch144(&console,"/root");
    assert(strstr(log713,"Rejected update listing signature."));
    gitView144(&console,"HEAD",true);
    assert(strstr(log713,"Signed release snapshot: 10"));
    assert(nsame("/apps/manual/readme","10",2));
    readonly12=false;
    puts("PASS: HTTPS-only feed, offline Git snapshot, rejected index retains local state");
    simulated=(Boot11){.running=0,.revision={15,16}};
    restart142(&console,16);assert(!resets && !flushes);
    valid_slots=true;
    restart142(&console,15);restart142(&console,17);assert(!resets && !flushes);
    restart142(&console,16);assert(!resets && flushes==1);
    flush_ok=true;restart142(&console,16);assert(resets==1 && flushes==2);
    puts("PASS: installed lookup, Python flags, reboot gate and failed disk flush");
    puts("PASS: 14.1 signed listing, filenames, cache, no-write repeat, ISO blocks and corruption");
    fclose(disk);
    puts("PASS: direct signed catalog, no-write login/plan, NPKG install + history, relay calls forbidden");
}
#endif

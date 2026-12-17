#ifndef NULLOS_77_TEST
#include "../drivers/boot11.h"
static unsigned size12 __attribute__((section(".data")))=0;
static bool fetch11(void *ctx,unsigned serial,unsigned block,uint8_t *out,unsigned want)
{
    if(!helper12){
        const char *err=block?0:https12_start("system.bin",size12);
        if(!err)err=https12_part(out,want);
        if(err)print_line(ctx,err);
        return !err;
    }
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
    static uint64_t start __attribute__((section(".data")))=0;
    uint64_t now=timer_ticks();
    if(!pct)start=now;
    char detail[80]="NullOS / signed boot update";
    if(pct && pct<100 && now>start && equal(phase,"Downloading signed ISO")){
        unsigned seconds=(unsigned)((now-start)*(100-pct)/pct/100);
        unsigned rate=(unsigned)((uint64_t)size12*pct/(now-start)/1024);
        copy_string(detail,"ISO  ");str85(detail+length(detail),rate);
        append85(detail," KiB/s  ETA ");str85(detail+length(detail),seconds);
        append85(detail," s");
    }
    vga_progress10(ctx,detail,msg);
}
static void stage11(struct vga_console *c)
{
    uint32_t n;
    if(!nullfs_read_file(INDEX713,index713,CAT_MAX,&n)){
        tag10(c,false,"No catalog. Run ast update first.");return;
    }
    const uint8_t *r=catalog_ok(index713,n)?row85(index713,n,"system"):0;
    if(!r){tag10(c,false,"Missing signed system entry.");return;}
    size12=be713(r+28);
    bool pending;
    vga_putc(c,'\n');display11(c,"Checking release",0);
    const char *why=boot_stage11(index713,n,fetch11,display11,c,&pending);
    https12_close();
    display11(c,why?"Stopped":pending?"Verified next boot":"Already current",why?0:100);
    vga_putc(c,'\n');
    tag10(c,!why,why?why:pending?"Verified inactive slot. Reboot to activate.":"Running ISO is current.");
    history12(c,be713(index713+4),why?"kernel stage failed":pending?"verified next boot":"running image current");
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

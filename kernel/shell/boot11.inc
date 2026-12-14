#ifndef NULLOS_77_TEST
#include "../drivers/boot11.h"
static bool fetch11(void *ctx,unsigned serial,unsigned block,uint8_t *out,unsigned want)
{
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
    vga_progress10(ctx,"NullOS / signed boot update",msg);
}
static void stage11(struct vga_console *c)
{
    uint32_t n;
    if(!nullfs_read_file(INDEX713,index713,CAT_MAX,&n)){
        tag10(c,false,"No catalog. Run ast update first.");return;
    }
    bool pending;
    vga_putc(c,'\n');display11(c,"Checking release",0);
    const char *why=boot_stage11(index713,n,fetch11,display11,c,&pending);
    display11(c,why?"Stopped":pending?"Verified next boot":"Already current",why?0:100);
    vga_putc(c,'\n');
    tag10(c,!why,why?why:pending?"Verified inactive slot. Reboot to activate.":"Running ISO is current.");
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

#include "../arch/x86_64/io.h"
#include "../drivers/ipv4.h"
#include "../drivers/wifi/ath10k/bmi.h"

static void wifi_host(struct vga_console *c,char *arg)
{
    char *val=split(arg);
    char op=equal(arg,"status")?'S':equal(arg,"scan")?'L':
            equal(arg,"saved")?'P':equal(arg,"connect")?'C':
            equal(arg,"disconnect")?'D':equal(arg,"forget")?'F':0;
    unsigned id=0;
    bool needs=op=='C'||op=='F';
    if(needs) {
        while(*val>='0' && *val<='9' && id<100) id=id*10+(*val++-'0');
    }
    if(!op || *val || (needs && (!id || id>99))) {
        print_line(c,"ast wifi host status|scan|saved|connect N|disconnect|forget N");
        return;
    }
    enum { U=0x3f8 };
    if(inb(U+5)==255){print_line(c,"COM1 unavailable.");return;}
    outb(U+3,3);outb(U+1,0);outb(U+3,128);
    outb(U,12);outb(U+1,0);outb(U+3,3);
    outb(U+2,7);outb(U+4,3);
    static uint32_t seq __attribute__((section(".data")))=0;
    char req[13]="W00000000S00\n";
    uint32_t tag=++seq;
    for(unsigned i=0;i<8;i++)
        req[8-i]="0123456789abcdef"[(tag>>(4*i))&15];
    req[9]=op;req[10]='0'+id/10;req[11]='0'+id%10;
    print_line(c,"Windows Wi-Fi / COM1");
    if(needs || op=='D') print_line(c,"Approve in the Windows helper within 25s.");
    uint64_t start=timer_ticks(),last=start;
    for(unsigned i=0;i<sizeof req;i++){
        while(!(inb(U+5)&32)){
            if(timer_ticks()-start>100){print_line(c,"COM1 TX timeout.");return;}
        }
        outb(U,req[i]);
    }
    static char buf[4096] __attribute__((section(".data")))={0};
    unsigned n=0;
    uint64_t limit=(needs || op=='D')?3600:1200;
    while(timer_ticks()-start<limit){
        uint8_t state=inb(U+5);
        if(state&30){print_line(c,"COM1 receive error. Retry.");return;}
        if(!(state&1)){
            if(timer_ticks()!=last){last=timer_ticks();net_poll();}
            __asm__ volatile("pause");
            continue;
        }
        uint8_t x=inb(U);
        if(n>=sizeof buf || (x!='\n' && (x<32 || x>126))){
            print_line(c,"Invalid host reply.");return;
        }
        buf[n++]=(char)x;
        if(n>=13 && x=='\n' && buf[n-2]=='.' && buf[n-3]=='\n'){
            bool ok=buf[9]=='\n';
            for(unsigned i=0;i<9;i++) if(buf[i]!=req[i]) ok=false;
            buf[n-2]=0;
            if(ok) vga_write(c,buf+10);
            else print_line(c,"Stale reply. Check host status.");
            return;
        }
    }
    print_line(c,"Host timeout. Check Windows before retrying.");
}

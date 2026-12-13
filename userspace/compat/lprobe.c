#include "linux.h"
int main(int argc,char **argv)
{
    (void)argv;
    if(argc!=1 || call3(39,0,0,0)<=0 || call3(24,0,0,0)!=0) return 1;
    if(say("Linux ABI: getpid + yield + write OK\n")) return 2;
    uint16_t win[4]={0};
    long r=call3(16,1,0x5413,(long)win);
    if(r==-25) return say("stdout: not a terminal\n");
    if(r<0) return 3;
    char buf[24];
    say("Terminal: ");say(decimal(buf+24,win[1]));say("x");
    say(decimal(buf+24,win[0]));
    return say("\n");
}

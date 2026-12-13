/* A first viewport for the editor port. ASCII, hard wrap, no writes. */
#include "linux.h"
int main(int argc,char **argv)
{
    if(argc!=2){say("nview: grant one file with --file PATH\n");return 2;}
    long fd=call3(257,-100,(long)argv[1],0);
    if(fd<0){say("nview: cannot open input\n");return 3;}
    uint16_t win[4]={0};
    long rc=call3(16,1,0x5413,(long)win);
    unsigned rows=20,cols=79;
    if(!rc && win[0]>5 && win[1]>1){
        if(win[0]<25) rows=win[0]-5;
        if(win[1]<80) cols=win[1]-1;
    }
    say("nview | read only\n");
    unsigned col=0;
    char line[80];
    long n=0;
    while(rows){
        uint8_t buf[512];
        n=call3(0,fd,(long)buf,sizeof buf);
        if(n<=0) break;
        for(long i=0;i<n && rows;i++){
            unsigned ch=buf[i];
            if(ch=='\r') continue;
            unsigned repeat=ch=='\t'?4-col%4:1;
            while(repeat-- && rows){
                if(ch!='\n' && col==cols){
                    line[col]=0;if(say(line) || say("\n")) return 4;
                    col=0;rows--;if(!rows) break;
                }
                if(ch!='\n') line[col++]=ch=='\t'?' ':(ch>=32 && ch<127?(char)ch:'?');
                if(ch=='\n'){
                    line[col]=0;if(say(line) || say("\n")) return 4;
                    col=0;rows--;
                }
            }
        }
    }
    if(col){line[col]=0;if(say(line) || say("\n")) return 4;}
    if(call3(3,fd,0,0)<0 || n<0) return 5;
    return say(rows?"[end]\n":"[preview limit]\n");
}

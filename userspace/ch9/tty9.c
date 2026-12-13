#include "c9.h"
int main(void){
    say("\033[32mTTY ready\033[0m - press one printable key\n");
    for(;;){
        char ch;long n=read(0,&ch,1);
        if(n==-11){call3(24,0,0,0);continue;}
        if(n!=1) return 2;
        if(ch==3 || ch==27) return 0;
        if(ch<32 || ch>126) continue;
        say("Key: ");write(1,&ch,1);return say("\n");
    }
}

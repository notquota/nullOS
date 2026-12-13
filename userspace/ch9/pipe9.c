#include "c9.h"
int main(void){
    int f[2],st=0;
    if(pipe(f)) return 2;
    volatile int local=1;
    int child=fork();
    if(child<0) return 3;
    if(!child){
        local=2;close(f[0]);
        if(write_all(f[1],"from child",10)) return 4;
        close(f[1]);return 17;
    }
    close(f[1]);
    if(waitpid(child,&st,0)!=child || st!=17*256 || local!=1) return 5;
    char text[11]={0};
    if(read(f[0],text,10)!=10 || strcmp(text,"from child") || read(f[0],text,1)!=0) return 6;
    close(f[0]);return puts("fork + pipe + wait: from child");
}

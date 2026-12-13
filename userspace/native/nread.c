#include "null.h"
/* Byte/line counter: never emit the input payload to the terminal. */
int main(int argc,char **argv){
    printf("nread  |  libnull.so  |  task %d\n",getpid());
    if(argc<2){puts("Usage: exec nread --file PATH");return 0;}
    int fd=open(argv[1],O_RDONLY);
    if(fd<0){puts("No matching input. Use --file PATH.");return 2;}
    long size=lseek(fd,0,SEEK_END);
    if(size<0 || lseek(fd,0,SEEK_SET)!=0){close(fd);return 3;}
    unsigned char *buf=malloc(4096);
    if(!buf){close(fd);return 4;}
    unsigned bytes=0,lines=0,zero=0,hash=2166136261u;
    for(;;){
        ssize_t n=read(fd,buf,4096);
        if(n<0){free(buf);close(fd);return 5;}
        if(!n) break;
        for(ssize_t i=0;i<n;i++){
            lines+=buf[i]=='\n';zero+=buf[i]==0;
            hash=(hash^buf[i])*16777619u;
        }
        bytes+=(unsigned)n;
    }
    free(buf);close(fd);
    printf("%s\nBytes: %u   LF: %u   NUL: %u   FNV-1a: %x\n",argv[1],bytes,lines,zero,hash);
    return bytes==(unsigned long)size?0:6;
}

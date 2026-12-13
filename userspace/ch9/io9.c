#include "c9.h"
int main(int argc,char **argv){
    if(argc!=2){puts("Use --out /root/io9.txt");return 2;}
    int fd=open(argv[1],2|64|512);
    if(fd<0){puts("No write grant.");return 3;}
    int other=dup(fd);
    const char line[]="NullOS 9: read, write, seek, dup and fstat passed.\n";
    char *p=calloc(1,sizeof line);
    if(other<0 || !p || write_all(fd,line,sizeof line-1) || lseek(other,0,0)!=0) return 4;
    uint64_t stat[18];
    if(call3(5,fd,(long)stat,0) || stat[6]!=sizeof line-1 ||
       read(fd,p,sizeof line)!=sizeof line-1 || strcmp(p,line)) return 5;
    say(p);free(p);
    return close(fd) || close(other);
}

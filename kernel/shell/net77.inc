#include "../drivers/inet77.h"

/* Accept hostnames, never raw URLs, header text or credentials. */
static void inet_cmd77(struct vga_console *c,bool http,const char *host)
{
    if(!*host){print_line(c,http?"Usage: http HOST":"Usage: nslookup HOST");return;}
    IP remote=0;
    const char *status_line=0;
    const char *err=http?inet_http_head(host,&remote,&status_line):inet_resolve(host,&remote);
    if(remote){
        vga_write(c,host);
        vga_write(c," -> ");
        ip_print(c,remote);
        vga_putc(c,'\n');
    }
    if(err){
        vga_write(c,(http && remote)?"TCP/HTTP: ":"Lookup: ");
        print_line(c,err);
    }else if(http){
        vga_write(c,"TCP 80: ");
        print_line(c,status_line);
    }
}

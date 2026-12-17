#ifndef NULLOS_77_TEST
#include "../drivers/https12.h"
#include "../updates/feed141.inc"
static bool helper12 __attribute__((section(".data")))=false;
/* Map the existing signed-catalog client to release filenames. Pass only
 * legacy application requests (not update failures) to the old relay. */
static bool direct12(struct vga_console *c,const char *q,unsigned limit,unsigned *n,bool progress)
{
    char leaf[65]={0};
    *n=0;
    if(limit>ITEM_MAX)return fail713(c,"Release item too large.");
    if(equal(q,"INDEX\n"))copy_string(leaf,"index.bin");
    else{
        bool block=q[0]=='B' && q[1]==' ';
        if(!block && !(q[0]=='G' && q[1]=='E' && q[2]=='T' && q[3]==' '))
            return fail713(c,"Unsupported repository operation.");
        const char *p=q+(block?2:4);
        unsigned i=0;
        while(*p && *p!=' ' && *p!='\n' && i<24)leaf[i++]=*p++;
        if(!i || i>=24)return fail713(c,"Invalid item.");
        if(block){
            if(*p++!=' ' || *p<'0' || *p>'9')return fail713(c,"Missing block.");
            leaf[i++]='.';
            while(*p>='0' && *p<='9' && i<42)leaf[i++]=*p++;
        }
        if(!equal(p,"\n"))return fail713(c,"Invalid release request.");
        copy_string(leaf+i,block?".blk":".bin");
    }
    if(progress){vga_write(c,"HTTPS: ");print_line(c,leaf);}
    const char *e=item141(leaf,bytes713+4,limit,n);
    if(!e)return true;
    print_line(c,origin12());
    if(tls_error12())metric(c,"TLS status: ",tls_error12());
    return fail713(c,e);
}
#endif

#ifndef NULLOS_77_TEST
#define HISTORY12 "/var/lib/ast-history"
static void history12(struct vga_console *c,unsigned serial,const char *result)
{
    uint8_t data[1536];uint32_t n=0;
    bool have=exists85(HISTORY12);
    if(have && !nullfs_read_file(HISTORY12,data,sizeof data,&n)){
        print_line(c,"History unavailable.");return;
    }
    if(!result){
        if(!n)print_line(c,"No recorded updates yet.");
        for(unsigned i=0;i<n;i++){
            unsigned ch=data[i];
            vga_putc(c,ch=='\n'||(ch>=32 && ch<=126)?(char)ch:'?');
        }
        return;
    }
    char entry[96]="Release ";
    str85(entry+length(entry),serial);append85(entry,helper12?" (relay) ":" (HTTPS) ");
    append85(entry,result);append85(entry,"\n");
    unsigned skip=0,len=length(entry);
    while(n-skip+len>sizeof data){
        while(skip<n && data[skip++]!='\n'){}
    }
    for(unsigned i=skip;i<n;i++)data[i-skip]=data[i];
    n-=skip;
    for(unsigned i=0;i<len;i++)data[n++]=entry[i];
    if(!(have?nullfs_write_file(HISTORY12,data,n):ncreate(HISTORY12,data,n)))
        print_line(c,"[ WARN ] History not saved.");
}
static void rollback12(struct vga_console *c)
{
    unsigned slot;
    const char *why=boot_fallback12(&slot);
    if(why){tag10(c,false,why);return;}
    tag10(c,true,"Older slot verified. No disk changes.");
    print_line(c,slot?"Reboot and press B at the boot prompt.":"Reboot and press A at the boot prompt.");
    print_line(c,"One boot only. Shared apps and files do not roll back.");
}
#endif

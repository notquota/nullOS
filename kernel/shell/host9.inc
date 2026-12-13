/* Restrict the relay to fixed verbs. Never evaluate input as a host command. */
static void git_cmd9(struct vga_console *c,char *cwd,char *arg)
{
    char *rest=split(arg);
    if(equal(arg,"hash-object") && *rest){
        const char *prefix="/apps/gitmini/hash-object --file ";
        char line[SHELL_LINE_CAPACITY+64];
        if(length(prefix)+length(rest)>=sizeof line){print_line(c,"Path too long.");return;}
        copy_string(line,prefix);copy_string(line+length(prefix),rest);
        command89(c,cwd,0,false,true,line);return;
    }
    const char *q=0;
    if(equal(arg,"rev-parse") && equal(rest,"HEAD")) q="G HEAD\n";
    if(!*rest){
        if(equal(arg,"log")) q="G LOG\n";
        if(equal(arg,"ls-files")) q="G FILES\n";
        if(equal(arg,"fetch")) q="G FETCH\n";
        if(equal(arg,"status")) q="G STATUS\n";
        if(equal(arg,"--version")) q="G VERSION\n";
    }
    if(!q){
        print_line(c,"Local: git hash-object PATH (install gitmini first)");
        print_line(c,"Host release: git status | log | fetch | rev-parse HEAD | ls-files");
        return;
    }
    unsigned n;
    if(!fetch713(c,q,1800,&n,false)) return;
    for(unsigned i=0;i<n;i++){
        unsigned char ch=bytes713[4+i];
        vga_putc(c,ch=='\n'||(ch>=32 && ch<=126)?ch:'?');
    }
    if(n && bytes713[3+n]!='\n') vga_putc(c,'\n');
}

static bool editor_rpc9(struct vga_console *c,const char *code,const char *action,unsigned *n)
{
    char line[480];
    if(length(action)>440) return false;
    copy_string(line,"N ");copy_string(line+2,code);
    line[18]=' ';copy_string(line+19,action);copy_string(line+length(line),"\n");
    bool ok=fetch713(c,line,8193,n,false);
    crypto_wipe(line,sizeof line);return ok;
}
static bool nano_ack9(struct vga_console *c,const char *code,const char *action)
{
    unsigned n;
    return editor_rpc9(c,code,action,&n) && n==2 && bytes713[4]=='O' && bytes713[5]=='K';
}
static void gnano9(struct vga_console *c,const char *cwd,const struct shell_session *s,
                   struct system_config *cfg,const char *arg,shell_input_fn input)
{
    char code[18]={0},line[404]={0};
    crypto_wipe(&ed,sizeof ed);
    if(!*arg || !resolve_path(cwd,arg,ed.path) || !leaf9(ed.path) ||
       !e_open(s,cfg) || ed.len>8192){
        print_line(c,"gnano: use a non-private /root/NAME, ASCII text up to 8 KiB.");goto end;
    }
    print_line(c,"Sends text to the local VM host. Do not send secrets.");
    vga_write(c,"One-time host code (blank cancels): ");
    if(!input || !input(c,code,sizeof code,true) || length(code)!=16) goto end;
    for(unsigned i=0;i<16;i++)
        if(!((code[i]>='0' && code[i]<='9') || (code[i]>='a' && code[i]<='f'))) goto end;
    if(!nano_ack9(c,code,"START")) goto end;
    const char *hex="0123456789abcdef";
    for(unsigned off=0;off<ed.len;){
        unsigned j=2;line[0]='D';line[1]=' ';
        while(j<402 && off<ed.len){
            unsigned v=(unsigned char)ed.buf[off++];
            line[j++]=hex[v>>4];line[j++]=hex[v&15];
        }
        line[j]=0;
        if(!nano_ack9(c,code,line)) goto end;
    }
    if(!nano_ack9(c,code,"EDIT")) goto end;
    print_line(c,"Approve on the host, save and exit GNU nano. Return here and press Enter.");
    for(;;){
        char key=editor_read_key();if(!key || key==27 || key==KEY_CANCEL) goto end;
        if(key!='\n') continue;
        unsigned n;
        if(!editor_rpc9(c,code,"READ",&n)) goto end;
        if(n==4 && bytes713[4]=='W'){print_line(c,"Host still editing. Press Enter after closing.");continue;}
        if(!n || bytes713[4]!='='){print_line(c,"Edit cancelled.");goto end;}
        for(unsigned i=1;i<n;i++){
            uint8_t k=bytes713[4+i];if(k!='\n' && k!='\t' && (k<32 || k>126)) goto end;
        }
        ed.pos=0;
        if(!e_change(ed.len,(const char *)bytes713+5,n-1)) goto end;
        ed.pos=0;ed.msg="Review edit. ^O save, ^X exit, ^Z undo.";
        vga_live(c);
        for(;;){
            e_draw(c);key=editor_read_key();
            if(!key || !e_key(key,s,cfg)) break;
        }
        vga_overlay(c,0,0,0);break;
    }
end:
    crypto_wipe(&ed,sizeof ed);crypto_wipe(code,sizeof code);
    crypto_wipe(line,sizeof line);crypto_wipe(bytes713,8197);
}

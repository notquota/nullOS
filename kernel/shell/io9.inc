/* Opt-in terminal. Never forward arbitrary control sequences to the console. */
static struct {
    struct vga_console *console;
    unsigned state,param;
    uint8_t base;
} term9 __attribute__((section(".data")))={0};
static int get9(void)
{
    char key;
    if(!keyboard_pop(&key)) return -1;
    if(key==KEY_CANCEL) return 3;
    if(key==27 || key=='\n' || key=='\t' || key=='\b' || (key>=32 && key<=126)) return key;
    return -1;
}
static void put9(char ch)
{
    struct vga_console *c=term9.console;
    if(term9.state==1){term9.state=ch=='['?2:0;term9.param=0;return;}
    if(term9.state==2){
        if(ch>='0' && ch<='9' && term9.param<100){term9.param=term9.param*10+ch-'0';return;}
        unsigned p=term9.param;
        if(ch=='m'){
            const unsigned colors[]={0,4,2,6,1,5,3,7};
            if(!p || p==39) c->color=term9.base;
            if(p>=30 && p<=37) c->color=(c->color&240)|colors[p-30];
            if(p>=90 && p<=97) c->color=(c->color&240)|8|colors[p-90];
        }
        term9.state=0;return;
    }
    if(ch==27){term9.state=1;return;}
    vga_putc(c,ch=='\n'||ch=='\t'||(ch>=32&&ch<=126)?ch:'?');
}
static bool leaf9(const char *p)
{
    if(!ancestor("/root",p) || length(p)<=6 || p[6]=='.' || protected_file(p)) return false;
    for(unsigned i=6;p[i];i++){
        char k=p[i];
        if(i>=6+NULLFS_NAME_MAX || !(k=='_' || k=='-' || k=='.' ||
           (k>='a' && k<='z') || (k>='A' && k<='Z') || (k>='0' && k<='9'))) return false;
    }
    return true;
}
static struct io9 output9 __attribute__((section(".data")))={0};
static void commit9(struct vga_console *c,const char *p)
{
    if(!output9.dirty){print_line(c,"lx: no output requested by application.");return;}
    struct nullfs_entry e;
    if(!leaf9(p) || nullfs_lookup(p,&e) || !nullfs_create_entry(p,NULLFS_FILE,0)){
        print_line(c,"lx: cannot create new output.");return;
    }
    unsigned mode=0600,uid=0;
    uint32_t got;
    if(!nf_attr(p,&mode,&uid,true) || !nullfs_write_file(p,output9.data,output9.size) ||
       !nullfs_read_file(p,ed.snapshot,EMAX,&got) || got!=output9.size ||
       !crypto_equal(output9.data,(const uint8_t *)ed.snapshot,got)){
        print_line(c,"lx: save or verification failed; check new file.");
    }else{vga_write(c,"Saved: ");print_line(c,p);}
    crypto_wipe(ed.snapshot,sizeof ed.snapshot);
}

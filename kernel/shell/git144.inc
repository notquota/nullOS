/* Read the signed release Git snapshot without contacting the VM host. */
static void gitFetch144(struct vga_console *c,char *cwd){
    crypto_wipe(&tx85,sizeof tx85);tx85.c=c;tx85.cwd=cwd;
    crypto_wipe(&up10,sizeof up10);
    if(!connect10())return;
    unsigned n;
    const uint8_t *row=row85(index713,tx85.indexlen,"gitrefs");
    Info85 refs;
    if(!row || !fetchDoc85(row,&n) || !parse85(&refs,row,bytes713+4,n) ||
       refs.nd || refs.version!=up10.serial){
        print_line(c,"No verified release Git snapshot. Local refs retained.");
    }else if(plan85(c,cwd,row,tx85.indexlen,bytes713+4,n,exists85("/apps/gitrefs"))){
        metric(c,"Fetched release snapshot ",up10.serial);
    }
#ifndef NULLOS_77_TEST
    release141();f141.len=0;
#endif
}
static void gitView144(struct vga_console *c,const char *leaf,bool status){
    Info85 v;
    tx85.c=c;
    if(!exists85("/apps/gitrefs/.npkg")){
        print_line(c,"No local release snapshot. Run git fetch.");return;
    }
    if(!local85("gitrefs",&v,true))return;
    bool listed=false;
    for(unsigned i=0;i<v.nf;i++)if(equal(v.files[i].name,leaf))listed=true;
    unsigned n;
    char path[80];
    path85(path,"/apps/gitrefs",leaf);
    if(!listed || !nullfs_read_file(path,bytes713,ITEM_MAX,&n)){
        print_line(c,"Missing release snapshot file.");return;
    }
    if(status){
        metric(c,"Signed release snapshot: ",v.version);
        vga_write(c,"Release HEAD: ");
    }
    for(unsigned i=0;i<n;i++){
        unsigned x=bytes713[i];
        vga_putc(c,x=='\n'||(x>=32 && x<=126)?(char)x:'?');
    }
    if(!n || bytes713[n-1]!='\n')vga_putc(c,'\n');
}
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
    if(equal(arg,"rev-parse") && equal(rest,"HEAD")){gitView144(c,"HEAD",false);return;}
    if(!*rest){
        if(equal(arg,"fetch")){gitFetch144(c,cwd);return;}
        if(equal(arg,"status")){gitView144(c,"HEAD",true);return;}
        if(equal(arg,"log")){gitView144(c,"log",false);return;}
        if(equal(arg,"ls-files")){gitView144(c,"files",false);return;}
        if(equal(arg,"--version")){print_line(c,"NullOS release Git viewer 14.4");return;}
    }
    print_line(c,"Local: git hash-object PATH");
    print_line(c,"Release snapshot: git status | fetch | log | rev-parse HEAD | ls-files");
}

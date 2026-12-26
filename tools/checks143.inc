void *kvmalloc(size_t n){return malloc(n);}
bool kvfree(void *p){free(p);return true;}
/* The real ELF inspector runs. Stop before handing control to user mode. */
static unsigned launches;
static const char *expect143;
bool keyboard_pop(char *ch){(void)ch;return false;}
bool user_runtime_run(unsigned ticks){(void)ticks;abort();}
size_t user_task_snapshot(struct user_task_info *s,size_t n){(void)s;(void)n;return 0;}
bool user_task_stop(uint64_t id){(void)id;abort();}
bool user_task_reap(uint64_t id){(void)id;abort();}
bool spawn89(const void *bytes,size_t n,const struct args89 *a,uint64_t *id){
    (void)id;
    assert(n>64 && bytes && a->compat813 && !strcmp(a->argv[0],expect143));
    if(!strcmp(expect143,"python2"))assert(a->count==2 && a->bytes && a->size);
    launches++;
    return false;
}
static void launchTest143(const char *leaf,const char *entry,const char *arg){
    unsigned before=launches;
    char line[256];strcpy(line,arg);expect143=entry;
    package143(&console,"/root",leaf,line);
    if(launches!=before+1){fprintf(stderr,"Failed %s: %s",leaf,log713);abort();}
}
static void dump143(const void *data,uint32_t n,void *fp){assert(fwrite(data,1,n,fp)==n);}
static void imageTest143(const char *type){
    char args[120],path[80],out[80];
    snprintf(path,sizeof path,"/root/%s.img",type);
    snprintf(args,sizeof args,"%s %s",type,path);
    clearLog();
    format143(&console,"/root",args);
    if(!strstr(log713,"created and verified")){fprintf(stderr,"%s",log713);abort();}
    assert(nullfs_mount() && nullfs_directory_init());
    snprintf(args,sizeof args,"%s %s",type,path);
    readonly12=true;
    format143(&console,"/root",args);
    assert(strstr(log713,"already exists"));
    readonly12=false;
    snprintf(out,sizeof out,"%s.out",type);
    FILE *fp=fopen(out,"wb");assert(fp);
    assert(nullfs_stream_file(path,dump143,fp));fclose(fp);
    assert(nullfs_unlink(path));
}
int main(void){
    disk=fopen("scratch.img","r+b");assert(disk);
    assert(nullfs_mount() && nullfs_directory_init() && rootfs_init());
    check(17,false,false,"Installed pkgstore");
    assert(sync143(&console));
    readonly12=true;assert(sync143(&console));readonly12=false;
    clearLog();
    launchTest143("lxutils.npkg","lprobe","");
    launchTest143("/packages/lxutils.deb","lprobe","");
    launchTest143("test.tar.gz","probe","");
    launchTest143("test.tar.xz","probe","");
    launchTest143("test.pkg.tar","probe","");
    launchTest143("test.pkg.tar","view","--entry view");
    launchTest143("lxutils.deb","nview","--entry nview");
    launchTest143("gitmini.pkg.tar.gz","hash-object","");
    launchTest143("npy.npkg","python2","--entry python2 --file /apps/npy/demo.py");
    Info85 v;
    char path[100],entry[48];
    assert(store143(&console,&v) && bound143(&v,"lxutils.deb",path));
    assert(bound143(&v,"lxutils.deb.npkg",path));
    unsigned size,n;
    uint8_t *raw=read89(path,1048576,&size),*image=malloc(524288);
    assert(raw && image && extract143(raw,size,"",image,&n,entry) && !strcmp(entry,"lprobe"));
    assert(nsame("/apps/lxutils/lprobe",image,n));
    assert(!extract143(raw,size,"missing",image,&n,entry));
    assert(!extract143(raw,size-1,"",image,&n,entry));
    raw[size-1]^=1;assert(!extract143(raw,size,"",image,&n,entry));free(raw);
    assert(bound143(&v,"npy.npkg",path));
    raw=read89(path,1048576,&size);
    assert(raw && extract143(raw,size,"python2",image,&n,entry));
    assert(nsame("/apps/npy/python2",image,n));
    free(raw);free(image);
    assert(nullfs_write_file("/packages/lxutils.deb","edit",4));
    assert(!bound143(&v,"lxutils.deb",path));
    char bad[]="fat32 /dev/sda.img";
    readonly12=true;
    format143(&console,"/root",bad);
    readonly12=false;
    assert(!exists85("/dev/sda.img"));
    imageTest143("fat32");
    if(exists85("/apps/formats/ntfs.seed"))imageTest143("ntfs");
    fclose(disk);
    puts("PASS: signed store install, cache, extracted ELF bytes, damage rejection, image writes, remount and no overwrite");
}

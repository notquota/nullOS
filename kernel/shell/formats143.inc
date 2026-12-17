/* Signed, indexed templates. NullFS builds the file backwards, then we
 * verify the result forwards. Every offset is relative to a regular file. */
enum { IMAGE143=64u*1024*1024, BLOCK143=4092, COUNT143=(IMAGE143+4091)/4092,
       DATA143=12+4*(COUNT143+1) };
typedef struct {
    const uint8_t *index,*payload;
    unsigned size,position,volume;
    bool fat,ok;
} Template143;
static bool template143(Template143 *t,const uint8_t *data,unsigned n,bool fat,unsigned id){
    if(n<DATA143 || be713(data)!=(fat?0x46313433u:0x4e313433u) ||
       be713(data+4)!=IMAGE143 || be713(data+8)!=COUNT143 || be713(data+12) ||
       be713(data+DATA143-4)!=n-DATA143)return false;
    *t=(Template143){data+12,data+DATA143,n-DATA143,0,id,fat,true};
    return true;
}
static bool imageBlock143(void *ctx,uint32_t offset,uint8_t *dst,uint32_t n){
    Template143 *t=ctx;
    if(offset>=IMAGE143 || offset%BLOCK143 || n>BLOCK143 ||
       n!=(IMAGE143-offset<BLOCK143?IMAGE143-offset:BLOCK143))return false;
    const uint8_t *slot=t->index+4*(offset/BLOCK143);
    unsigned start=be713(slot),end=be713(slot+4);
    if(end<start || end>t->size || end-start>n+1)return false;
    if(start!=end && !unpack85(t->payload+start,end-start,n))return false;
    for(unsigned i=0;i<n;i++)dst[i]=start==end?0:tx85.buf[i];
    /* Change just the serial field in both copies of the boot sector. */
    unsigned primary=t->fat?67:72;
    unsigned backup=primary+(t->fat?6*512:IMAGE143-512);
    for(unsigned i=0;i<4;i++){
        if(primary+i>=offset && primary+i-offset<n)dst[primary+i-offset]=(uint8_t)(t->volume>>(8*i));
        if(backup+i>=offset && backup+i-offset<n)dst[backup+i-offset]=(uint8_t)(t->volume>>(8*i));
    }
    return true;
}
static void compare143(const void *data,uint32_t n,void *ctx){
    Template143 *t=ctx;
    uint8_t block[BLOCK143];
    if(!t->ok || !imageBlock143(t,t->position,block,n) || !crypto_equal(data,block,n)){t->ok=false;return;}
    t->position+=n;
}
static bool createImage143(const char *path,Template143 *t){
    uint32_t free;
    if(!leaf9(path) || !suffix143(path,".img") || exists85(path) ||
       !nullfs_free_count(&free) || free<COUNT143 ||
       !nullfs_create_entry(path,NULLFS_FILE,0))return false;
    if(nf_fill_empty(path,IMAGE143,imageBlock143,t) && nullfs_stream_file(path,compare143,t) &&
       t->ok && t->position==IMAGE143)return true;
    (void)nullfs_unlink(path);
    return false;
}
static void format143(struct vga_console *c,char *cwd,char *args){
    char *name=split(args),path[SHELL_PATH_CAPACITY];
    bool fat=equal(args,"fat32");
    if((!fat && !equal(args,"ntfs")) || !*name || !resolve_path(cwd,name,path) ||
       !leaf9(path) || !suffix143(path,".img")){
        print_line(c,"format fat32|ntfs /root/NAME.img (new 64 MiB image only)");return;
    }
    if(exists85(path)){print_line(c,"File already exists. Nothing changed.");return;}
    Info85 v;
    tx85.c=c;
    const char *source=fat?"/apps/formats/fat32.seed":"/apps/formats/ntfs.seed";
    if(!local85("formats",&v,true) || !exists85(source)){
        print_line(c,"Missing verified template. Check ast verify formats and build options.");return;
    }
    unsigned id=2166136261u,n;
    for(unsigned i=0;path[i];i++)id=(id^(uint8_t)path[i])*16777619u;
    uint8_t *seed=read89(source,1048576,&n);
    Template143 t;
    bool ok=seed && template143(&t,seed,n,fat,id);
    if(ok){
        print_line(c,"Writing and verifying 64 MiB. Wait for completion.");
        ok=createImage143(path,&t);
    }
    if(seed)kvfree(seed);
    print_line(c,ok?"Image created and verified.":"Image failed. Check space, file and template.");
}

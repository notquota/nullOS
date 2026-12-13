/* NPKG v1: signed by the enclosing AST catalog. Flat, data-only files.
 * Keep a private copy of the matching catalog and original package in its
 * directory so verification remains possible after an index change. */
typedef struct {
    const uint8_t *data;
    unsigned n;
    const char *leaf;
} NFile;
typedef struct {
    unsigned count;
    NFile file[16];
    char dir[40],receipt[56],text[1100];
} NPlan;

static bool nleaf(const uint8_t *s)
{
    bool stop=false;
    for(unsigned i=0;i<48;i++){
        unsigned ch=s[i];
        if(!ch){stop=true;continue;}
        if(stop) return false;
        if((ch>='a' && ch<='z') || (ch>='A' && ch<='Z') || (ch>='0' && ch<='9')) continue;
        if(!i || (ch!='.' && ch!='_' && ch!='-')) return false;
    }
    return s[0] && stop;
}
static bool nname(const char *s)
{
    if(!s || *s<'a' || *s>'z' || equal(s,"system")) return false;
    for(unsigned i=0;s[i];i++){
        unsigned ch=(uint8_t)s[i];
        if(i>=23 || !((ch>='a' && ch<='z') || (ch>='0' && ch<='9') || ch=='-')) return false;
    }
    return true;
}
static void npaths(NPlan *plan,const char *name)
{
    copy_string(plan->dir,"/apps/");
    copy_string(plan->dir+6,name);
    copy_string(plan->receipt,"/var/lib/packages/npkg-");
    copy_string(plan->receipt+length(plan->receipt),name);
}
static void npath(char *out,const NPlan *plan,const char *leaf)
{
    copy_string(out,plan->dir);
    copy_string(out+length(out),"/");
    copy_string(out+length(out),leaf);
}
static bool nparse(NPlan *plan,const uint8_t *row,const uint8_t *data,unsigned n)
{
    if(n<40 || n>ITEM_MAX || be713(data)!=0x4e504b47 || be713(data+4)!=1 ||
       !crypto_equal(row,data+8,28) || !nname((const char *)row) ||
       !be713(data+32) || !payload_ok(row,data,n)) return false;
    unsigned count=be713(data+36),pos=40;
    if(!count || count>16) return false;
    plan->count=count;
    npaths(plan,(const char *)row);
    copy_string(plan->text,"NPKG v1  ");
    copy_string(plan->text+length(plan->text),plan->dir);
    copy_string(plan->text+length(plan->text),"  revision ");
    unsigned rev=be713(row+24),k=10;
    char version[11]={0};
    do {version[--k]='0'+rev%10;rev/=10;}while(rev);
    copy_string(plan->text+length(plan->text),version+k);
    copy_string(plan->text+length(plan->text),"\n");
    for(unsigned i=0;i<count;i++){
        if(n-pos<84 || !nleaf(data+pos)) return false;
        const char *leaf=(const char *)(data+pos);
        for(unsigned j=0;j<i;j++) if(equal(leaf,plan->file[j].leaf)) return false;
        unsigned size=be713(data+pos+48);
        const uint8_t *hash=data+pos+52;
        pos+=84;
        if(size>n-pos) return false;
        uint8_t actual[32];
        sha713(data+pos,size,actual);
        if(!crypto_equal(hash,actual,32)) return false;
        plan->file[i]=(NFile){data+pos,size,leaf};
        copy_string(plan->text+length(plan->text),leaf);
        copy_string(plan->text+length(plan->text),"\n");
        pos+=size;
    }
    return pos==n;
}
typedef struct { const uint8_t *p;unsigned left;bool ok; } NCompare;
static void ncompare(const void *part,uint32_t len,void *ctx)
{
    NCompare *c=ctx;
    if(!c->ok || len>c->left || !crypto_equal(c->p,part,len)){c->ok=false;return;}
    c->p+=len;c->left-=len;
}
static bool nsame(const char *p,const void *data,unsigned size)
{
    NCompare cmp={data,size,true};
    return nullfs_stream_file(p,ncompare,&cmp) && cmp.ok && !cmp.left;
}
static bool ncreate(const char *p,const void *data,unsigned size)
{
    if(!nullfs_create_entry(p,NULLFS_FILE,0)) return false;
    if(nullfs_write_file(p,data,size) && nsame(p,data,size)) return true;
    (void)nullfs_unlink(p);
    return false;
}
static void ninstall(struct vga_console *c,const uint8_t *row,unsigned indexlen,
                     const uint8_t *data,unsigned len)
{
    NPlan plan;
    if(!nparse(&plan,row,data,len)){fail713(c,"Malformed NPKG or catalog mismatch.");return;}
    struct nullfs_entry file;
    if(nullfs_lookup(plan.receipt,&file) || nullfs_lookup(plan.dir,&file)){
        fail713(c,"Already installed or destination occupied. Nothing replaced.");return;
    }
    uint32_t freeblocks;
    unsigned blocks=2+(len+4091)/4092+(indexlen+4091)/4092;
    for(unsigned i=0;i<plan.count;i++) blocks+=(plan.file[i].n+4091)/4092;
    if(!nullfs_free_count(&freeblocks) || freeblocks<blocks){
        fail713(c,"Insufficient free space for package and verification copy.");return;
    }
    if(!nullfs_create_entry(plan.dir,NULLFS_DIRECTORY,0)){
        fail713(c,"Cannot create package directory.");return;
    }
    char p[88];
    unsigned made=0;
    NFile items[18];
    items[0]=(NFile){index713,indexlen,".catalog"};
    items[1]=(NFile){data,len,".npkg"};
    for(unsigned i=0;i<plan.count;i++) items[2+i]=plan.file[i];
    for(;made<plan.count+2;made++){
        npath(p,&plan,items[made].leaf);
        if(!ncreate(p,items[made].data,items[made].n)) break;
    }
    if(made==plan.count+2 && ncreate(plan.receipt,plan.text,length(plan.text))){
        vga_write(c,"Installed and verified: ");print_line(c,plan.dir);return;
    }
    while(made){
        npath(p,&plan,items[--made].leaf);
        (void)nullfs_unlink(p);
    }
    fail713(c,nullfs_rmdir(plan.dir)?"Install failed; rolled back.":"Partial install. Inspect /apps.");
}

#include "lifecycle.inc"

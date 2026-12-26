#include "native.h"

extern const uint8_t _binary_libnull_so_start[],_binary_libnull_so_end[];
typedef struct {
    const uint8_t *data,*strings,*symbols;
    struct elf_plan plan;
    uint64_t tags[32],bias;
    unsigned count;
} Obj89;
static Obj89 app89 __attribute__((section(".data")))={0};
static Obj89 lib89 __attribute__((section(".data")))={0};

static uint64_t le89(const uint8_t *p,unsigned n)
{
    uint64_t v=0;
    for(unsigned i=0;i<n;i++) v|=(uint64_t)p[i]<<(8*i);
    return v;
}
static bool match89(const char *s,const char *t)
{
    if(!s || !t) return false;
    while(*s && *s==*t){s++;t++;}
    return *s==*t;
}
/* An offset has to fit within one segment. Tables are always file-backed. */
static const struct elf_segment *region89(const Obj89 *o,uint64_t offset,uint64_t size,
                                          unsigned flags,bool file)
{
    if(offset>=ELF_IMAGE_MAX || !size) return 0;
    uint64_t va=o->bias+offset;
    for(unsigned i=0;i<o->plan.count;i++){
        const struct elf_segment *s=&o->plan.segments[i];
        uint64_t n=file?s->file_size:s->memory_size;
        if((s->permissions&flags)==flags && va>=s->address &&
           va-s->address<n && size<=n-(va-s->address)) return s;
    }
    return 0;
}
static const uint8_t *view89(const Obj89 *o,uint64_t offset,uint64_t n)
{
    const struct elf_segment *s=region89(o,offset,n,USER_R,true);
    if(!s) return 0;
    return o->data+s->offset+((o->bias+offset)-s->address);
}
static const char *string89(const Obj89 *o,uint64_t at)
{
    if(at>=o->tags[10] || !o->strings[at]) return 0;
    for(uint64_t i=at;i<o->tags[10] && i-at<128;i++)
        if(!o->strings[i]) return (const char *)o->strings+at;
    return 0;
}
static bool dynamic89(Obj89 *o,const uint8_t *data,size_t n,bool library)
{
    o->data=data;o->bias=library?LIB89:USER_BASE;
    if(!elf_parse_pie(data,n,&o->plan,o->bias,library)) return false;
    const uint8_t *dyn=0;
    uint64_t len=0;
    for(unsigned i=0;i<32;i++) o->tags[i]=0;
    unsigned phnum=(unsigned)le89(data+56,2);
    for(unsigned i=0;i<phnum;i++){
        const uint8_t *ph=data+le89(data+32,8)+56*i;
        if(le89(ph,4)!=2) continue;
        if(dyn) return false;
        len=le89(ph+32,8);
        if(len<16 || len>2048 || len%16 || len>le89(ph+40,8)) return false;
        dyn=view89(o,le89(ph+16,8),len);
        if(!dyn || (uint64_t)(dyn-data)!=le89(ph+8,8)) return false;
    }
    if(!dyn) return false;
    uint32_t seen=0;
    bool end=false;
    for(unsigned i=0;i<len;i+=16){
        uint64_t tag=le89(dyn+i,8),value=le89(dyn+i+8,8);
        if(!tag){end=true;break;}
        if(tag==0x6ffffffbu){if(value&~UINT64_C(0x8000001))return false;continue;}
        if(tag==0x6ffffff9u) continue; /* RELACOUNT: apply the full table */
        switch(tag){
        case 1:case 2:case 3:case 4:case 5:case 6:case 7:case 8:case 9:
        case 10:case 11:case 14:case 16:case 20:case 21:case 23:case 30: break;
        default: return false;
        }
        if(seen&(1u<<tag)) return false;
        seen|=1u<<tag;
        o->tags[tag]=value;
    }
    uint64_t *t=o->tags;
    if(!end || (t[30]&~UINT64_C(10)) || !t[4] || !t[5] || !t[6] ||
       !t[10] || t[10]>65536 || t[11]!=24) return false;
    const uint8_t *hash=view89(o,t[4],8);
    if(!hash) return false;
    unsigned buckets=(unsigned)le89(hash,4);
    o->count=(unsigned)le89(hash+4,4);
    if(!o->count || o->count>1024 || !buckets || buckets>4096 ||
       !view89(o,t[4],8+4*(buckets+o->count))) return false;
    o->strings=view89(o,t[5],t[10]);o->symbols=view89(o,t[6],24*o->count);
    if(!o->symbols || !o->strings || *o->strings) return false;
    if(library)
        return !(seen&2) && !t[2] && !t[8] && !t[7] && !t[23] &&
               match89(string89(o,t[14]),"libnull.so");
    return match89(string89(o,t[1]),"libnull.so") &&
           (!t[2] || (t[23] && t[20]==7)) && (!t[8] || (t[7] && t[9]==24));
}
static bool symbol89(const Obj89 *app,unsigned index,uint64_t *target)
{
    if(!index || index>=app->count) return false;
    const uint8_t *sym=app->symbols+24*index;
    if(le89(sym+6,2)!=0 || (sym[4]!=0x12 && sym[4]!=0x10)) return false;
    const char *name=string89(app,le89(sym,4));
    if(!name) return false;
    for(unsigned i=1;i<lib89.count;i++){
        const uint8_t *src=lib89.symbols+24*i;
        if(src[4]!=0x12 || !le89(src+6,2) || !match89(name,string89(&lib89,le89(src,4)))) continue;
        uint64_t off=le89(src+8,8);
        if(!region89(&lib89,off,1,USER_X,true)) return false;
        *target=lib89.bias+off;return true;
    }
    return false;
}
static bool map89(const Obj89 *o,const struct user_backend *b,void *space)
{
    if(!b) return true;
    for(unsigned i=0;i<o->plan.count;i++){
        const struct elf_segment *s=&o->plan.segments[i];
        if(!b->map_zero(space,s->page_base,s->page_size,s->permissions) ||
           (s->file_size && !b->load(space,s->address,o->data+s->offset,s->file_size))) return false;
    }
    return true;
}
static bool bind89(const struct user_backend *b,void *space,struct info89 *out,bool plt)
{
    const Obj89 *o=&app89;
    uint64_t len=o->tags[plt?2:8];
    if(!len) return true;
    if(len>24*512 || len%24) return false;
    const uint8_t *rel=view89(o,o->tags[plt?23:7],len);
    if(!rel) return false;
    for(unsigned i=0;i<len;i+=24){
        const uint8_t *p=rel+i;
        uint64_t where=le89(p,8),value=0,add=le89(p+16,8);
        unsigned type=(unsigned)le89(p+8,4),index=(unsigned)le89(p+12,4);
        if((where&7) || !region89(o,where,8,USER_W,false)) return false;
        if(type==8 && !plt && !index && region89(o,add,1,USER_R,false)){
            value=o->bias+add;
        }else if((plt?type==7:type==6) && !add && symbol89(o,index,&value)){
            out->imports++;
        }else return false;
        if(b && !b->load(space,o->bias+where,&value,8)) return false;
    }
    return true;
}
bool native89(const void *image,size_t n,const struct user_backend *b,void *space,struct info89 *out)
{
    if(!image || !out || n<64) return false;
    *out=(struct info89){0};
    const uint8_t *data=image;
    if(le89(data+16,2)==2){
        app89.data=data;
        if(!elf_parse(data,n,&app89.plan)) return false;
    }else{
        size_t libsize=(uintptr_t)_binary_libnull_so_end-(uintptr_t)_binary_libnull_so_start;
        if(!dynamic89(&app89,data,n,false) ||
           !dynamic89(&lib89,_binary_libnull_so_start,libsize,true)) return false;
        out->dynamic=true;
    }
    out->entry=app89.plan.entry;
    if(!map89(&app89,b,space)) return false;
    return !out->dynamic || (map89(&lib89,b,space) && bind89(b,space,out,true) && bind89(b,space,out,false));
}
/* Stack: argc, argv pointers, NULL, empty envp, AT_NULL. Entry RSP aligned 16. */
bool stack89(const struct args89 *a,const struct user_backend *b,void *space,uint64_t *rsp)
{
    if(!a || !a->count || a->count>ARGS89 || a->size>INPUT_MAX89 || (a->size && !a->bytes)) return false;
    uint64_t words[ARGS89+5]={0};
    uint64_t base=USER_TOP-4096,at=sizeof words;
    words[0]=a->count;
    if(!b->map_zero(space,USER_STACK_BASE,USER_STACK_SIZE,USER_R|USER_W)) return false;
    for(unsigned i=0;i<a->count;i++){
        const char *s=a->argv[i];size_t n=0;
        if(!s) return false;
        while(n<1024 && s[n]) n++;
        if(n==1024 || n+1>4096-at || !b->load(space,base+at,s,n+1)) return false;
        words[i+1]=base+at;at+=n+1;
    }
    if(!b->load(space,base,words,sizeof words)) return false;
    if(a->file){
        struct {uint64_t size;char path[256];} hdr={.size=a->size};
        unsigned i=0;
        while(i<255 && a->file[i]){hdr.path[i]=a->file[i];++i;}
        uint64_t size=(sizeof hdr+a->size+4095)&~UINT64_C(4095);
        if(!i || a->file[i] || !b->map_zero(space,INPUT89,size,USER_R) ||
           !b->load(space,INPUT89,&hdr,sizeof hdr) ||
           (a->size && !b->load(space,INPUT89+sizeof hdr,a->bytes,a->size))) return false;
    }
    *rsp=base;
    return true;
}

/* Explicit opt-in Linux ABI: no interpreter, TLS, init arrays, dynamic
 * dependencies or symbol binding. Only local R_X86_64_RELATIVE fixups. */
bool linux813(const void *image,size_t n,const struct user_backend *b,void *space,struct info89 *out)
{
    const uint8_t *p=image;
    if(!p || !out || n>512*1024 || !elf_parse_pie(p,n,&app89.plan,USER_BASE,false)) return false;
    app89.data=p;app89.bias=USER_BASE;
    bool found=false;
    uint64_t rela=0,size=0,entsize=0,count=0;
    unsigned seen=0;
    for(unsigned i=0;i<le89(p+56,2);i++){
        const uint8_t *h=p+le89(p+32,8)+56*i;
        if(le89(h,4)!=2) continue;
        uint64_t len=le89(h+32,8);
        if(found || !len || len>2048 || len%16 || len>le89(h+40,8)) return false;
        found=true;
        const uint8_t *d=view89(&app89,le89(h+16,8),len);
        if(!d || (uint64_t)(d-p)!=le89(h+8,8)) return false;
        bool end=false;
        for(unsigned j=0;j<len;j+=16){
            uint64_t tag=le89(d+j,8),value=le89(d+j+8,8);
            if(!tag){end=true;break;}
            if((tag>=7 && tag<=9) || tag==0x6ffffff9){
                unsigned bit=tag==0x6ffffff9?8u:1u<<(tag-7);
                if(seen&bit) return false;
                seen|=bit;
                if(tag==7) rela=value;
                else if(tag==8) size=value;
                else if(tag==9) entsize=value;
                else count=value;
                continue;
            }
            if(tag==4 || tag==5 || tag==6 || tag==10 || tag==11 || tag==0x6ffffef5) continue;
            /* Eager binding is already enforced for all admitted fixups.
             * Allow DF_BIND_NOW and DF_1_NOW, but no other new flags. */
            if((tag==21 && !value) || (tag==24 && !value) ||
               (tag==30 && value==8) ||
               (tag==0x6ffffffb && (value==0x8000000 || value==0x8000001))) continue;
            return false;
        }
        if(!end) return false;
    }
    const uint8_t *table=0;
    if(seen){
        if((seen&7)!=7 || entsize!=24 || !size || size%24 ||
           size>512*24 || count>size/24) return false;
        table=view89(&app89,rela,size);
        if(!table) return false;
        for(unsigned i=0;i<size;i+=24){
            uint64_t dst=le89(table+i,8);
            if(le89(table+i+8,8)!=8 || (dst&7) ||
               !region89(&app89,dst,8,USER_W,false) ||
               !region89(&app89,le89(table+i+16,8),1,USER_R,false)) return false;
        }
    }
    *out=(struct info89){.entry=app89.plan.entry};
    if(!map89(&app89,b,space)) return false;
    if(b) for(unsigned i=0;i<size;i+=24){
        uint64_t value=USER_BASE+le89(table+i+16,8);
        if(!b->load(space,USER_BASE+le89(table+i,8),&value,8)) return false;
    }
    return true;
}

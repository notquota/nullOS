/* N141 | catalog size (BE32) | signed NUL7 | one 86-byte record per
 * catalog row | RSA signature. Each bundle repeats this index before
 * its hashed manifest and length-prefixed blocks (or the raw ISO). */
#include "../mm/pmm.h"
#define CACHE141 "/kernel/updates/"
enum { MAP141=8+CAT_MAX+16*86+256 };
static struct {
    uint8_t map[MAP141];
    unsigned len,cat,pages,active;
    uint8_t *data;
    bool preview;
} f141 __attribute__((section(".data")))={0};

static void release141(void){
    for(unsigned j=0;j<f141.pages;j++)
        (void)pmm_free_page((uint64_t)(uintptr_t)f141.data+4096ull*j);
    f141.pages=0;f141.data=0;
}
static const uint8_t *record141(unsigned i){
    return f141.map+8+f141.cat+86*i;
}
static bool name141(const char *s){
    unsigned n=0;
    while(n<49 && s[n]){
        char c=s[n++];
        if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||
             c=='-'||c=='_'||c=='.'))return false;
    }
    if(n<13 || n>48 || !crypto_equal((const uint8_t*)s,(const uint8_t*)"Null-",5)
       || !equal(s+n-7,".bundle"))return false;
    for(;n<49;n++)if(s[n])return false;
    return true;
}
static const char *index141(void){
    unsigned n;
    release141();f141.len=0;
    const char *e=https12_get("index",f141.map,MAP141,&n);
    if(e)return e;
    if(!feed_signature141(f141.map,n))return "Rejected update listing signature.";
    unsigned cat=be713(f141.map+4);
    if(cat>CAT_MAX || cat<328 || cat+264>n || !catalog_ok(f141.map+8,cat))
        return "Invalid embedded catalog.";
    unsigned count=(cat-264)/64;
    if(n!=264+cat+count*86)return "Wrong bundle count.";
    f141.cat=cat;
    for(unsigned i=0;i<count;i++){
        const uint8_t *r=record141(i),*row=f141.map+16+64*i;
        unsigned z=be713(r+49);
        bool iso=equal((const char*)row,"system");
        if(r[85]>1 || !name141((const char*)r) || z<be713(row+28) ||
           z>(iso?24u*1024*1024-1536:9u*1024*1024) || (iso && z!=be713(row+28)))
            return "Invalid bundle name or size.";
        for(unsigned j=0;j<i;j++)if(crypto_equal(r,record141(j),49))return "Duplicate bundle.";
    }
    f141.len=n;return 0;
}
static bool valid141(const uint8_t *r){
    uint8_t h[32];
    if(!crypto_equal(f141.data,f141.map,f141.len))return false;
    sha713(f141.data+f141.len,be713(r+49),h);
    return crypto_equal(h,r+53,32);
}
/* NullFS has 56 entries per directory. Reclaim only cached files whose
 * first block has a valid older listing authenticating that exact name. */
static void prune141(void){
    static uint8_t first[NULLFS_BLOCK_SIZE] __attribute__((section(".data")))={0};
    for(unsigned slot=0;slot<NULLFS_ROOT_ENTRIES;slot++){
        struct nullfs_entry ent;
        if(!nullfs_entry_at_path("/kernel/updates",slot,&ent) || ent.type!=NULLFS_FILE ||
           ent.size<328 || !nullfs_read_block(ent.first_block,first))continue;
        const uint8_t *p=first+4;
        unsigned cat=be713(p+4);
        if(cat<328 || cat>CAT_MAX || (cat-264)%64 ||
           be713(p+12)>=be713(f141.map+12))continue;
        unsigned count=(cat-264)/64,n=264+cat+count*86;
        if(ent.size<=n || !feed_signature141(p,n))continue;
        for(unsigned j=0;j<count;j++){
            const uint8_t *r=p+8+cat+j*86;
            if(name141((const char*)r) && equal(ent.name,(const char*)r) &&
               ent.size-n==be713(r+49)){
                char file[80]=CACHE141;
                copy_string(file+length(file),ent.name);
                (void)nullfs_unlink(file);
                break;
            }
        }
    }
}
static const char *load141(unsigned i){
    if(f141.data && f141.active==i)return 0;
    release141();
    const uint8_t *r=record141(i);
    unsigned size=f141.len+be713(r+49),pages=(size+4095)/4096;
    uint64_t a;
    if(!pmm_run11(pages,&a))return "Insufficient contiguous RAM for bundle.";
    f141.pages=pages;f141.data=(uint8_t*)(uintptr_t)a;f141.active=i;
    char path[80]=CACHE141;
    copy_string(path+length(path),(const char*)r);
    uint32_t n;
    if(nullfs_read_file(path,f141.data,size,&n) && n==size && valid141(r))return 0;
    const char *err=https12_get((const char*)r,f141.data,size,&n);
    if(!err && (n!=size || !valid141(r)))err="Rejected bundle signature, size or digest.";
    if(!err && !f141.preview){
        struct nullfs_entry ent;
        if((!nullfs_lookup(path,&ent) && !nullfs_create_entry(path,NULLFS_FILE,0)) ||
           !nullfs_write_file(path,f141.data,size) ||
           !nullfs_read_file(path,f141.data,size,&n) || n!=size || !valid141(r))
            err="Update cache write/readback failed. Check /kernel/updates and free space.";
    }
    if(err)release141();
    return err;
}
static const char *item141(const char *leaf,uint8_t *out,unsigned limit,unsigned *n){
    if(equal(leaf,"index.bin")){
        const char *err=index141();
        if(err)return err;
        if(f141.cat>limit)return "Catalog too large.";
        *n=f141.cat;
        for(unsigned j=0;j<*n;j++)out[j]=f141.map[8+j];
        return 0;
    }
    if(!f141.len){
        const char *err=index141();
        if(err)return err;
    }
    if(!crypto_equal(f141.map+8,index713,f141.cat))return "Feed changed. Run ast update.";
    for(unsigned i=0;i<(f141.cat-264)/64;i++){
        const uint8_t *row=f141.map+16+64*i;
        const char *name=(const char*)row;
        unsigned k=length(name),doc=be713(row+28);
        if(length(leaf)<=k || leaf[k]!='.' || !crypto_equal(row,(const uint8_t*)leaf,k))continue;
        const char *tail=leaf+k+1;
        bool manifest=equal(tail,"bin");
        if(manifest && doc<=limit && !equal(name,"system")){
            char p[48]="/apps/";
            copy_string(p+6,name);copy_string(p+6+k,"/.npkg");
            if(nullfs_read_file(p,out,doc,n) && payload_ok(row,out,*n))return 0;
        }
        const char *err=load141(i);
        if(err)return err;
        const uint8_t *b=f141.data+f141.len;
        unsigned off=0,size=doc,total=be713(record141(i)+49);
        if(!manifest){
            unsigned block=0;
            if(*tail<'0'||*tail>'9')return "Bad block number.";
            while(*tail>='0' && *tail<='9'){
                if(block>9999)return "Block out of range.";
                block=10*block+(*tail++-'0');
            }
            if(!equal(tail,".blk"))return "Bad block leaf.";
            off=doc;
            for(unsigned j=0;;j++){
                if(total-off<4)return "Block missing.";
                size=be713(b+off);off+=4;
                if(!size || size>32737 || size>total-off)return "Invalid block size.";
                if(j==block)break;
                off+=size;
            }
        }
        if(size>limit)return "Bundle item too large.";
        for(unsigned j=0;j<size;j++)out[j]=b[off+j];
        *n=size;return 0;
    }
    return "Item absent from signed listing.";
}
static const char *iso141(unsigned serial,unsigned block,uint8_t *out,unsigned want){
    if(!block){
        const char *e=index141();
        if(e)return e;
    }
    if(!f141.len || be713(f141.map+12)!=serial ||
       !crypto_equal(f141.map+8,index713,f141.cat))return "System catalog changed.";
    for(unsigned i=0;i<(f141.cat-264)/64;i++){
        if(!equal((const char*)f141.map+16+64*i,"system"))continue;
        unsigned size=be713(record141(i)+49);
        if(block>size/65536 || want>size-block*65536)return "ISO range rejected.";
        const char *err=load141(i);
        if(err)return err;
        const uint8_t *p=f141.data+f141.len+block*65536;
        for(unsigned j=0;j<want;j++)out[j]=p[j];
        if(block*65536+want==size)release141();
        return 0;
    }
    return "System bundle missing.";
}

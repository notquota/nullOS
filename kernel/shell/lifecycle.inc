/* NPKG2: catalog authenticates the manifest and its table of block hashes.
 * One shell transaction at a time. Never writes a fetched byte to a live file.
 * Working storage is bounded independently of package payload size. */
enum { GROUP85=4092*8, LIMIT85=8*1024*1024, DOC85=10240, MAX85=16 };
typedef struct {char name[24];unsigned min;} Dep85;
typedef struct {char name[48];unsigned size,group,hash;} File85;
typedef struct {
    char name[24],receipt[1100];
    unsigned version,nd,nf,total;
    Dep85 deps[8];
    File85 files[16];
} Info85;
typedef struct {
    Info85 now,old;
    uint8_t manifest[DOC85];
    unsigned len,phase;
    bool installed,busy,done,change,staged,rec;
} Node85;
static struct {
    Node85 nodes[MAX85];
    unsigned order[MAX85],count,used,indexlen;
    uint8_t buf[GROUP85],catalog[CAT_MAX];
    struct vga_console *c;
    const char *cwd;
    bool (*progress)(unsigned);
} tx85 __attribute__((section(".data")))={0};

static bool bad85(const char *s){return fail713(tx85.c,s);}
static void str85(char *out,unsigned x)
{
    unsigned i=10;char digits[11]={0};
    do {digits[--i]='0'+x%10;x/=10;}while(x);
    copy_string(out,digits+i);
}
static void append85(char *p,const char *s){copy_string(p+length(p),s);}
static void path85(char *p,const char *base,const char *leaf)
{
    copy_string(p,base);append85(p,"/");append85(p,leaf);
}
static void paths85(const char *name,unsigned stage,char *dir,char *rec)
{
    const char *prefix=stage==1?".stage-":stage==2?".prev-":"";
    copy_string(dir,"/apps/");append85(dir,prefix);append85(dir,name);
    copy_string(rec,"/var/lib/packages/");append85(rec,prefix);append85(rec,"npkg-");append85(rec,name);
}
static const uint8_t *row85(const uint8_t *cat,unsigned len,const char *name)
{
    for(unsigned pos=8;pos<len-256;pos+=64)
        if(equal((const char *)cat+pos,name)) return cat+pos;
    return 0;
}
static bool exists85(const char *p){struct nullfs_entry e;return nullfs_lookup(p,&e);}
static bool is285(const uint8_t *p,unsigned n)
{
    return n>=8 && be713(p)==0x4e504b47 && be713(p+4)==2;
}
static bool parse85(Info85 *v,const uint8_t *row,const uint8_t *p,unsigned n)
{
    if(!row || n<44 || n>DOC85 || !is285(p,n) || !payload_ok(row,p,n) ||
       !crypto_equal(row,p+8,28) || !nname((const char *)row)) return false;
    copy_string(v->name,(const char *)row);
    v->version=be713(row+24);v->nf=be713(p+36);v->nd=be713(p+40);v->total=0;
    if(!v->nf || v->nf>16 || v->nd>8 || n<44+28*v->nd) return false;
    copy_string(v->receipt,"NPKG v2  /apps/");append85(v->receipt,v->name);
    append85(v->receipt,"  revision ");str85(v->receipt+length(v->receipt),v->version);
    append85(v->receipt,"\n");
    unsigned pos=44,group=0;
    for(unsigned i=0;i<v->nd;i++,pos+=28){
        const char *s=(const char *)p+pos;
        unsigned min=be713(p+pos+24);
        if(s[23] || !nname(s) || equal(s,v->name) || !min) return false;
        for(unsigned j=length(s);j<24;j++) if(s[j]) return false;
        for(unsigned j=0;j<i;j++) if(equal(v->deps[j].name,s)) return false;
        copy_string(v->deps[i].name,s);v->deps[i].min=min;
    }
    for(unsigned i=0;i<v->nf;i++){
        if(n-pos<52 || !nleaf(p+pos)) return false;
        File85 *f=&v->files[i];
        copy_string(f->name,(const char *)p+pos);
        for(unsigned j=0;j<i;j++) if(equal(f->name,v->files[j].name)) return false;
        f->size=be713(p+pos+48);pos+=52;
        if(f->size>LIMIT85-v->total) return false;
        v->total+=f->size;f->hash=pos;f->group=group;
        unsigned parts=(f->size+GROUP85-1)/GROUP85;
        if(parts>(n-pos)/32) return false;
        pos+=parts*32;group+=parts;
        append85(v->receipt,f->name);append85(v->receipt,"\n");
    }
    return pos==n;
}
static bool hash85(const uint8_t *data,unsigned n,const uint8_t *expected)
{
    uint8_t sum[32];sha713(data,n,sum);
    return crypto_equal(sum,expected,32);
}
typedef struct { const uint8_t *hash;unsigned left,used;bool ok; } Check85;
static void verifyPart85(const void *src,uint32_t n,void *arg)
{
    Check85 *h=arg;
    if(!h->ok || n>h->left || n>GROUP85-h->used){h->ok=false;return;}
    const uint8_t *p=src;
    for(unsigned i=0;i<n;i++) tx85.buf[h->used++]=p[i];
    h->left-=n;
    if(h->used==GROUP85 || !h->left){
        h->ok=hash85(tx85.buf,h->used,h->hash);
        h->used=0;h->hash+=32;
    }
}
static bool file85(const char *path,const File85 *f,const uint8_t *doc)
{
    struct nullfs_entry e;
    Check85 h={doc+f->hash,f->size,0,true};
    return nullfs_lookup(path,&e) && e.type==NULLFS_FILE && e.size==f->size &&
           nullfs_stream_file(path,verifyPart85,&h) && h.ok && !h.left && !h.used;
}
static bool clean85(const char *dir,unsigned wanted)
{
    struct nullfs_entry e,r;unsigned n=0;
    if(!nullfs_lookup(dir,&e) || e.type!=NULLFS_DIRECTORY) return false;
    for(unsigned i=0;i<NULLFS_ROOT_ENTRIES;i++){
        int rc=nf_slot(e.first_block,i,&r);
        if(rc<0) return false;
        if(rc) n++;
    }
    return n==wanted;
}
/* Load an old receipt from the signed catalog captured on its install date.
 * V1 includes the complete archive; V2 keeps only the hash manifest. */
static bool local85(const char *name,Info85 *v,bool files)
{
    char dir[48],rec[68],p[104];
    paths85(name,0,dir,rec);
    uint32_t n;
    path85(p,dir,".catalog");
    if(!nullfs_read_file(p,tx85.catalog,CAT_MAX,&n) || !catalog_ok(tx85.catalog,n))
        return bad85("Missing or invalid installed catalog.");
    const uint8_t *row=row85(tx85.catalog,n,name);
    path85(p,dir,".npkg");
    if(!row || !nullfs_read_file(p,bytes713,ITEM_MAX,&n)) return bad85("Missing installed metadata.");
    bool v2=is285(bytes713,n);
    NPlan old;
    if(v2){
        if(!parse85(v,row,bytes713,n)) return bad85("Bad installed manifest.");
    }else{
        if(!nparse(&old,row,bytes713,n)) return bad85("Bad installed v1 archive.");
        copy_string(v->name,name);v->version=be713(row+24);v->nf=old.count;v->nd=0;
        copy_string(v->receipt,old.text);
        for(unsigned i=0;i<old.count;i++) copy_string(v->files[i].name,old.file[i].leaf);
    }
    if(!nsame(rec,v->receipt,length(v->receipt))) return bad85("Receipt mismatch.");
    if(!files) return true;
    if(!clean85(dir,v->nf+2)) return bad85("Extra or missing files; no changes.");
    for(unsigned i=0;i<v->nf;i++){
        path85(p,dir,v->files[i].name);
        if(!(v2?file85(p,&v->files[i],bytes713):nsame(p,old.file[i].data,old.file[i].n))){
            vga_write(tx85.c,"Changed or missing: ");print_line(tx85.c,p);return false;
        }
    }
    return true;
}
static bool unpack85(const uint8_t *p,unsigned n,unsigned want)
{
    if(!n || want>GROUP85) return false;
    if(p[0]==0 && n==want+1){
        for(unsigned i=0;i<want;i++) tx85.buf[i]=p[i+1];
        return true;
    }
    if(p[0]!=1) return false;
    unsigned out=0;
    for(unsigned i=1;i<n;){
        unsigned code=p[i++],k=(code&127)+1;
        if(k>want-out) return false;
        if(code&128){
            if(i==n) return false;
            while(k--) tx85.buf[out++]=p[i];
            ++i;
        }else{
            if(k>n-i) return false;
            while(k--) tx85.buf[out++]=p[i++];
        }
    }
    return out==want;
}
typedef struct { Node85 *node;File85 *file;unsigned last; } Source85;
static bool read85(void *ctx,uint32_t offset,uint8_t *out,uint32_t count)
{
    Source85 *r=ctx;File85 *f=r->file;
    unsigned part=offset/GROUP85,at=offset%GROUP85;
    if(offset>=f->size || count>f->size-offset || count>GROUP85-at) return false;
    if(part!=r->last){
        unsigned want=f->size-part*GROUP85;
        if(want>GROUP85) want=GROUP85;
        char request[48]="B ";
        append85(request,r->node->now.name);append85(request," ");
        str85(request+length(request),f->group+part);append85(request,"\n");
        unsigned n;
        if(!fetch713(tx85.c,request,GROUP85+1,&n,false) ||
           !unpack85(bytes713+4,n,want) ||
           !hash85(tx85.buf,want,r->node->manifest+f->hash+part*32))
            return bad85("Invalid or incomplete package block.");
        if(tx85.progress && !tx85.progress(want)) return false;
        r->last=part;
    }
    for(unsigned j=0;j<count;j++) out[j]=tx85.buf[at+j];
    return true;
}
static bool clear85(const Info85 *v,unsigned stage)
{
    char dir[48],rec[68],p[104];paths85(v->name,stage,dir,rec);
    for(unsigned i=0;i<v->nf+2;i++){
        path85(p,dir,i<v->nf?v->files[i].name:i==v->nf?".npkg":".catalog");
        if(exists85(p) && !nullfs_unlink(p)) return false;
    }
    return nullfs_rmdir(dir);
}
static bool stage85(Node85 *x)
{
    Info85 *v=&x->now;
    char dir[48],rec[68],p[104];paths85(v->name,1,dir,rec);
    if(!tx85.progress){vga_write(tx85.c,"Staging ");vga_write(tx85.c,v->name);metric(tx85.c,"  bytes: ",v->total);}
    if(!nullfs_create_entry(dir,NULLFS_DIRECTORY,0)) return false;
    x->staged=true;
    path85(p,dir,".catalog");
    if(!ncreate(p,index713,tx85.indexlen)) return false;
    path85(p,dir,".npkg");
    if(!ncreate(p,x->manifest,x->len)) return false;
    for(unsigned i=0;i<v->nf;i++){
        File85 *f=&v->files[i];
        Source85 src={x,f,~0u};
        path85(p,dir,f->name);
        if(!nullfs_create_entry(p,NULLFS_FILE,0) ||
           !nf_fill_empty(p,f->size,read85,&src) || !file85(p,f,x->manifest)) return false;
    }
    if(!ncreate(rec,v->receipt,length(v->receipt))) return false;
    x->rec=true;
    return true;
}
static bool swap85(Node85 *x,bool undo)
{
    char live[48],old[48],fresh[48],r[68],b[68],t[68];
    paths85(x->now.name,0,live,r);paths85(x->now.name,1,fresh,t);paths85(x->now.name,2,old,b);
    if(!undo){
        if(x->installed){
            if(!nf_move(live,old)) return false;
            x->phase=1;
            if(!nf_move(r,b)) return false;
        }
        x->phase=2;
        if(!nf_move(fresh,live)) return false;
        x->phase=3;
        if(!nf_move(t,r)) return false;
        x->phase=4;return true;
    }
    if(x->phase>=4 && !nf_move(r,t)) return false;
    if(x->phase>=3 && !nf_move(live,fresh)) return false;
    if(x->installed){
        if(x->phase>=2 && !nf_move(b,r)) return false;
        if(x->phase>=1 && !nf_move(old,live)) return false;
    }
    x->phase=0;return true;
}
static bool undo85(void)
{
    bool ok=true;
    for(unsigned i=tx85.used;i;i--){
        Node85 *x=&tx85.nodes[tx85.order[i-1]];
        if(!x->staged) continue;
        if(!swap85(x,true)){ok=false;continue;}
        if(x->rec){
            char dir[48],rec[68];paths85(x->now.name,1,dir,rec);
            if(!nullfs_unlink(rec)) ok=false;
        }
        if(!clear85(&x->now,1)) ok=false;
    }
    return bad85(ok?"Install failed. Rolled back.":"Incomplete rollback. Inspect staging and previous files.");
}
static bool commit85(void)
{
    for(unsigned i=0;i<tx85.used;i++)
        if(!stage85(&tx85.nodes[tx85.order[i]])) return undo85();
    for(unsigned i=0;i<tx85.used;i++)
        if(!swap85(&tx85.nodes[tx85.order[i]],false)) return undo85();
    for(unsigned i=0;i<tx85.used;i++){
        Node85 *x=&tx85.nodes[tx85.order[i]];
        if(x->installed){
            char d[48],r[68];paths85(x->now.name,2,d,r);
            if(!clear85(&x->old,2) || !nullfs_unlink(r))
                print_line(tx85.c,"Upgrade live; previous files need cleanup.");
        }
        vga_write(tx85.c,"Installed ");vga_write(tx85.c,x->now.name);
        metric(tx85.c," revision ",x->now.version);
    }
    return true;
}
static bool fetchDoc85(const uint8_t *row,unsigned *n)
{
    char req[40]="GET ";
    append85(req,(const char *)row);append85(req,"\n");
    return fetch713(tx85.c,req,be713(row+28),n,false) && payload_ok(row,bytes713+4,*n);
}
/* One signed candidate per name. All reachable candidates must meet every
 * minimum; the resulting plan is topologically sorted before writing files. */
static bool solve85(const char *name,unsigned min,const uint8_t *first,unsigned len)
{
    const uint8_t *row=row85(index713,tx85.indexlen,name);
    if(!row || be713(row+24)<min) return bad85("Missing dependency or insufficient revision.");
    for(unsigned i=0;i<tx85.count;i++){
        Node85 *seen=&tx85.nodes[i];
        if(equal(seen->now.name,name))
            return seen->done?true:bad85("Dependency cycle.");
    }
    if(tx85.count>=MAX85 || be713(row+28)>DOC85) return bad85("Package graph or manifest too large.");
    unsigned id=tx85.count++;
    Node85 *x=&tx85.nodes[id];
    if(!first){
        if(!fetchDoc85(row,&len)) return bad85("Dependency download failed.");
        first=bytes713+4;
    }
    if(!parse85(&x->now,row,first,len)) return bad85("Expected signed NPKG v2 metadata.");
    x->len=len;
    for(unsigned i=0;i<len;i++) x->manifest[i]=first[i];
    char dir[48],rec[68],path[104];
    paths85(name,0,dir,rec);
    x->installed=exists85(rec);
    if(x->installed!=exists85(dir)) return bad85("Destination occupied or incomplete install.");
    if(x->installed){
        if(!local85(name,&x->old,true)) return false;
        if(x->old.version>x->now.version) return bad85("Package downgrade refused.");
        if(x->old.version==x->now.version){
            path85(path,dir,".npkg");
            if(!nsame(path,x->manifest,len)) return bad85("Conflicting payload at same revision.");
        }else if(ancestor(dir,tx85.cwd)) return bad85("Leave the package directory first.");
    }
    x->change=!x->installed || x->old.version<x->now.version;
    if(x->change){
        for(unsigned j=1;j<=2;j++){
            paths85(name,j,dir,rec);
            if(exists85(dir) || exists85(rec)) return bad85("Staging or backup path already exists.");
        }
    }
    for(unsigned i=0;i<x->now.nd;i++){
        Dep85 *d=&x->now.deps[i];
        if(!solve85(d->name,d->min,0,0)) return false;
    }
    x->done=true;
    if(x->change) tx85.order[tx85.used++]=id;
    return true;
}
static void show85(const Info85 *v)
{
    vga_write(tx85.c,v->name);metric(tx85.c," revision ",v->version);
    if(!v->nd) print_line(tx85.c,"No dependencies.");
    for(unsigned i=0;i<v->nd;i++){
        vga_write(tx85.c,"  ");vga_write(tx85.c,v->deps[i].name);
        metric(tx85.c," >= ",v->deps[i].min);
    }
}
static bool plan85(struct vga_console *c,const char *cwd,const uint8_t *row,
                   unsigned indexlen,const uint8_t *data,unsigned n,bool upgrade)
{
    crypto_wipe(&tx85,sizeof tx85);tx85.c=c;tx85.cwd=cwd;tx85.indexlen=indexlen;
    if(!solve85((const char *)row,1,data,n)) return false;
    Node85 *root=&tx85.nodes[0];
    if(upgrade && !root->installed) return bad85("Not installed. Use ast install NAME.");
    if(!upgrade && root->installed && root->change) return bad85("Already installed. Use ast upgrade NAME.");
    if(!tx85.used){print_line(c,"Already current. Nothing replaced.");return true;}
    uint32_t avail;unsigned required=0;
    for(unsigned i=0;i<tx85.used;i++){
        Node85 *x=&tx85.nodes[tx85.order[i]];
        required+=3+(x->len+4091)/4092;
        for(unsigned j=0;j<x->now.nf;j++) required+=(x->now.files[j].size+4091)/4092;
    }
    if(!nullfs_free_count(&avail) || required>avail) return bad85("Not enough space to stage transaction.");
    return commit85();
}
static bool reverse85(const char *name)
{
    struct nullfs_entry dir,e;
    if(!nullfs_lookup("/var/lib/packages",&dir)) return bad85("Database offline.");
    Info85 info;
    for(unsigned i=0;i<NULLFS_ROOT_ENTRIES;i++){
        int rc=nf_slot(dir.first_block,i,&e);
        if(rc<0) return bad85("Cannot read package database.");
        if(!rc || length(e.name)<6 || !crypto_equal((const uint8_t *)e.name,(const uint8_t *)"npkg-",5)) continue;
        const char *other=e.name+5;
        if(equal(name,other)) continue;
        if(!nname(other) || !local85(other,&info,false)) return bad85("Cannot validate dependent packages.");
        for(unsigned k=0;k<info.nd;k++){
            if(equal(info.deps[k].name,name)){
                vga_write(tx85.c,"Required by ");print_line(tx85.c,other);return false;
            }
        }
    }
    return true;
}
static void nlocal(struct vga_console *c,const char *name,bool remove,const char *cwd)
{
    tx85.c=c;
    Info85 info;
    if(!nname(name) || !local85(name,&info,true)) return;
    char dir[48],rec[68];paths85(name,0,dir,rec);
    if(!remove){
        Info85 dep;
        for(unsigned i=0;i<info.nd;i++){
            if(!local85(info.deps[i].name,&dep,true) || dep.version<info.deps[i].min){
                bad85("Dependency verification failed.");return;
            }
        }
        print_line(c,"Signature and all installed files verified.");return;
    }
    if(ancestor(dir,cwd)){bad85("Leave the package directory first.");return;}
    if(!reverse85(name)) return;
    if(!clear85(&info,0) || !nullfs_unlink(rec)){bad85("Removal incomplete. Check /apps.");return;}
    print_line(c,"Removed verified package.");
}
static void extra85(struct vga_console *c,const char *cmd,const char *name,const char *cwd)
{
    tx85.c=c;
    if(equal(cmd,"deps")){
        unsigned end,n;
        Info85 doc;
        if(!catalog713(c,&end,false)) return;
        const uint8_t *row=row85(index713,end+256,name);
        if(!row || !fetchDoc85(row,&n) || !parse85(&doc,row,bytes713+4,n)){
            bad85("Expected a repository NPKG v2 package.");return;
        }
        show85(&doc);return;
    }
    if(equal(cmd,"upgrade")){
        unsigned end,n;
        if(!catalog713(c,&end,false)) return;
        const uint8_t *row=row85(index713,end+256,name);
        if(!row || !fetchDoc85(row,&n)){bad85("No verified upgrade candidate.");return;}
        (void)plan85(c,cwd,row,end+256,bytes713+4,n,true);return;
    }
    Info85 doc;
    if(local85(name,&doc,false)) show85(&doc);
}

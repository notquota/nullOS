#include "identity.h"
#include "crypto.h"
#include "../fs/directory.h"
#include "../fs/remove.h"

/* Single-console metadata. Only login's original root record grants access. */
#define DATA __attribute__((section(".data")))
#define V1_SIZE (16u + 96u*37u)
#define HEAD 16u
#define USER_ROW 136u
#define SIZE (HEAD + IDENTITY_CAP*(37u+USER_ROW) + 4u)
_Static_assert(ACCOUNT_NAME_MAX==32 && CRYPTO_SALT_SIZE==16 && CRYPTO_HASH_SIZE==32,
               "Change the on-disk layout before changing field widths");
struct credential { uint8_t salt[16], hash[32]; };
static struct identity_record users[IDENTITY_CAP+1] DATA={0};
static struct identity_record groups[IDENTITY_CAP+2] DATA={0};
static struct credential secrets[IDENTITY_CAP+1] DATA={0};
static unsigned nu DATA=0,ng DATA=0,next_uid DATA=0,next_gid DATA=0;
static uint8_t raw[SIZE] DATA={0};

static bool eq(const char *a,const char *b)
{
    while (*a && *a==*b) {++a;++b;}
    return *a==*b;
}
static void copy(char *d,const char *s) {while ((*d++=*s++)) {}}
static unsigned get(const uint8_t *p) {return p[0]+256u*p[1];}
static void put(uint8_t *p,unsigned x) {p[0]=(uint8_t)x;p[1]=(uint8_t)(x>>8);}
static uint32_t crc(unsigned n)
{
    uint32_t c=~0u;
    for (unsigned i=0;i<n;i++) {
        c^=raw[i];
        for(unsigned j=0;j<8;j++) c=(c>>1)^((c&1)?0xedb88320u:0);
    }
    return ~c;
}
unsigned identity_count(bool g) {return g?ng:nu;}
const struct identity_record *identity_at(bool g,unsigned i)
{
    return i>=identity_count(g)?0:(g?groups:users)+i;
}
static struct identity_record *find(bool g,const char *name)
{
    for(unsigned i=0;i<identity_count(g);i++) {
        struct identity_record *e=(g?groups:users)+i;
        if(eq(e->name,name)) return e;
    }
    return 0;
}
const struct identity_record *identity_find(bool g,const char *name)
{
    return find(g,name);
}
bool identity_member(const struct identity_record *u,unsigned gid)
{
    if (u->gid==gid) return true;
    for(unsigned i=0;gid && i<EXTRA_GROUPS;i++)
        if(u->extra[i]==gid) return true;
    return false;
}
static bool valid_gid(unsigned gid)
{
    for(unsigned i=1;i<ng;i++) if(groups[i].id==gid) return true;
    return false;
}
static bool valid_name(const char *s)
{
    return account_valid_name(s) && !eq(s,"root");
}
static void clear(void)
{
    crypto_wipe(raw,sizeof raw);
    crypto_wipe(secrets,sizeof secrets);
    crypto_wipe(users,sizeof users);
    crypto_wipe(groups,sizeof groups);
    nu=ng=0;
}
static enum identity_result read_db(void)
{
    if(!account_root_name(users[0].name)) return ID_IO;
    groups[0]=(struct identity_record){.name="root"};
    groups[1]=(struct identity_record){.name="users",.id=100,.gid=100};
    nu=1;ng=2;next_uid=next_gid=1000;
    struct nullfs_entry etc,e;
    if(!nullfs_lookup("/etc",&etc) || etc.type!=NULLFS_DIRECTORY) return ID_IO;
    bool found=false;
    for(unsigned i=0;i<NULLFS_ROOT_ENTRIES;i++) {
        int rc=nf_slot(etc.first_block,i,&e);
        if(rc<0) return ID_IO;
        if(rc && eq(e.name,".identities")) {found=true;break;}
    }
    if(!found) return ID_OK;
    bool old=e.size==V1_SIZE;
    if(e.type!=NULLFS_FILE || (!old && e.size!=SIZE)) return ID_DAMAGED;
    uint32_t n;
    if(!nullfs_read_file(IDENTITY_PATH,raw,SIZE,&n) || n!=e.size) return ID_IO;
    const char *magic=old?"NULID001":"NULID002";
    for(unsigned i=0;i<8;i++) if(raw[i]!=magic[i]) return ID_DAMAGED;
    uint32_t sum=crc(n-4);
    for(unsigned i=0;i<4;i++) if(raw[n-4+i]!=(uint8_t)(sum>>(8*i))) return ID_DAMAGED;
    unsigned gc=get(raw+8),uc=get(raw+10);
    if(gc>IDENTITY_CAP || uc>IDENTITY_CAP) return ID_DAMAGED;
    next_uid=old?1000+uc:get(raw+12);
    next_gid=old?1000+gc:get(raw+14);
    if(next_uid<1000 || next_gid<1000) return ID_DAMAGED;
    unsigned off=old?12:HEAD;
    for(unsigned j=0;j<gc+uc;j++) {
        bool g=j<gc;
        const uint8_t *p=raw+off;
        unsigned id=get(p),gid=get(p+2);
        const char *name=(const char *)(p+4);
        if(p[36] || !valid_name(name) || find(g,name) || id<1000 ||
           id>=(g?next_gid:next_uid) || (g?gid!=id:!valid_gid(gid))) return ID_DAMAGED;
        if(old && id!=1000+(g?j:j-gc)) return ID_DAMAGED;
        for(unsigned k=0;k<identity_count(g);k++)
            if(identity_at(g,k)->id==id) return ID_DAMAGED;
        struct identity_record *r=g?&groups[ng++]:&users[nu++];
        r->id=id;r->gid=gid;copy(r->name,name);
        off+=old||g?37:USER_ROW;
        if(g) continue;
        r->locked=true;
        if(old) continue;
        if(p[37]>3 || p[70] || p[135]>1) return ID_DAMAGED;
        r->sudo_allowed=p[135]!=0;
        r->locked=(p[37]&1)!=0;r->has_password=(p[37]&2)!=0;
        if(p[38]) {
            if(!valid_name((const char *)(p+38))) return ID_DAMAGED;
            copy(r->home,(const char *)(p+38));
            for(unsigned k=1;k+1<nu;k++) if(eq(users[k].home,r->home)) return ID_DAMAGED;
        }
        if(!r->locked && (!r->has_password || !r->home[0])) return ID_DAMAGED;
        for(unsigned k=0;k<EXTRA_GROUPS;k++) {
            unsigned x=get(p+71+2*k);
            if(x && (!valid_gid(x) || identity_member(r,x))) return ID_DAMAGED;
            r->extra[k]=x;
        }
        for(unsigned k=0;k<16;k++) secrets[nu-1].salt[k]=p[87+k];
        for(unsigned k=0;k<32;k++) secrets[nu-1].hash[k]=p[103+k];
    }
    return ID_OK;
}
static enum identity_result load(void)
{
    clear();
    enum identity_result result=read_db();
    crypto_wipe(raw,sizeof raw);
    if(result!=ID_OK) clear();
    return result;
}
enum identity_result identity_load(void)
{
    enum identity_result result=load();
    crypto_wipe(secrets,sizeof secrets);
    return result;
}
bool identity_root_rename_ok(const char *name)
{
    if(identity_load()!=ID_OK) return false;
    const struct identity_record *r=find(false,name);
    return !r || !r->id;
}
static enum identity_result save(void)
{
    crypto_wipe(raw,sizeof raw);
    copy((char *)raw,"NULID002");
    put(raw+8,ng-2);put(raw+10,nu-1);put(raw+12,next_uid);put(raw+14,next_gid);
    unsigned off=HEAD;
    for(unsigned kind=0;kind<2;kind++) {
        bool g=kind==0;
        for(unsigned i=g?2:1;i<identity_count(g);i++) {
            const struct identity_record *r=identity_at(g,i);
            uint8_t *p=raw+off;
            put(p,r->id);put(p+2,r->gid);copy((char *)(p+4),r->name);
            off+=g?37:USER_ROW;
            if(g) continue;
            p[37]=(r->locked?1:0)|(r->has_password?2:0);
            p[135]=r->sudo_allowed?1:0;
            copy((char *)(p+38),r->home);
            for(unsigned k=0;k<EXTRA_GROUPS;k++) put(p+71+2*k,r->extra[k]);
            for(unsigned k=0;k<16;k++) p[87+k]=secrets[i].salt[k];
            for(unsigned k=0;k<32;k++) p[103+k]=secrets[i].hash[k];
        }
    }
    uint32_t sum=crc(SIZE-4);
    for(unsigned i=0;i<4;i++) raw[SIZE-4+i]=(uint8_t)(sum>>(8*i));
    struct nullfs_entry e;
    bool fresh=!nullfs_lookup(IDENTITY_PATH,&e);
    if(fresh && !nullfs_create_entry(IDENTITY_PATH,NULLFS_FILE,0)) return ID_IO;
    if(!nullfs_write_file(IDENTITY_PATH,raw,SIZE)) {
        if(fresh) (void)nullfs_unlink(IDENTITY_PATH);
        return ID_IO;
    }
    uint32_t n=0;
    if(!nullfs_read_file(IDENTITY_PATH,raw,SIZE,&n) || n!=SIZE ||
       crc(SIZE-4)!=sum || load()!=ID_OK) return ID_IO;
    return ID_OK;
}
static int home_state(const struct identity_record *u)
{
    if(!u->home[0]) return 0;
    char path[40]="/home/";
    copy(path+6,u->home);
    struct nullfs_entry e;
    unsigned mode,uid;
    return nullfs_lookup(path,&e) && e.type==NULLFS_DIRECTORY &&
        nf_attr(path,&mode,&uid,false) && uid==u->id && mode==0700;
}
/* Never claim an existing directory. Leave files intact on deletion. */
static enum identity_result make_home(struct identity_record *u)
{
    if(u->home[0]) return home_state(u)?ID_OK:ID_HOME;
    for(unsigned i=1;i<nu;i++) if(eq(users[i].home,u->name)) return ID_HOME;
    char path[40]="/home/";
    copy(path+6,u->name);
    if(!nullfs_create_entry(path,NULLFS_DIRECTORY,0)) return ID_HOME;
    unsigned mode=0700,uid=u->id;
    if(!nf_attr(path,&mode,&uid,true)) {
        (void)nullfs_rmdir(path);
        return ID_HOME;
    }
    copy(u->home,u->name);
    return ID_OK;
}
static enum identity_result add(bool g,const char *name,const char *primary)
{
    if(!valid_name(name)) return ID_INVALID;
    if(find(g,name)) return ID_EXISTS;
    if(g) {
        if(ng>=IDENTITY_CAP+2 || next_gid>=65535) return ID_FULL;
        struct identity_record *r=&groups[ng++];
        r->id=r->gid=next_gid++;copy(r->name,name);
        return ID_OK;
    }
    if(nu>=IDENTITY_CAP+1 || next_uid>=65535) return ID_FULL;
    struct identity_record *parent=find(true,primary && *primary?primary:"users");
    if(!parent || !parent->id) return ID_GROUP_MISSING;
    char path[40]="/home/";
    copy(path+6,name);
    struct nullfs_entry e;
    if(nullfs_lookup(path,&e)) return ID_HOME;
    for(unsigned i=1;i<nu;i++) if(eq(users[i].home,name)) return ID_HOME;
    /* Reserve the UID durably before assigning it to any filesystem object.
       A failed operation may leave a gap, but never recycle that UID. */
    unsigned uid=next_uid++,gid=parent->id;
    if(save()!=ID_OK) return ID_IO;
    struct identity_record *r=&users[nu++];
    r->id=uid;r->gid=gid;r->locked=true;
    copy(r->name,name);
    return make_home(r);
}
static enum identity_result finish(enum identity_result r)
{
    if(r==ID_OK) r=save();
    if(r!=ID_OK) clear();
    else crypto_wipe(secrets,sizeof secrets);
    return r;
}
enum identity_result identity_add(bool g,const char *name,const char *primary)
{
    enum identity_result result=load();
    return result==ID_OK?finish(add(g,name,primary)):result;
}
/* Derive before allocating a UID or home. Publish the user, credential
 * and unlocked state together, using the ordinary unprivileged users group. */
enum identity_result identity_register(const char *name,const char *password)
{
    if(!valid_name(name) || !password || !*password) return ID_INVALID;
    struct credential candidate={0};
    enum identity_result rc=load();
    if(rc!=ID_OK) return rc;
    if(find(false,name)) rc=ID_EXISTS;
    else if(!account_salt(candidate.salt)) rc=ID_ENTROPY;
    else if(!crypto_derive(password,candidate.salt,candidate.hash)) rc=ID_INVALID;
    else rc=add(false,name,"users");
    if(rc==ID_OK){
        secrets[nu-1]=candidate;
        users[nu-1].has_password=true;
        users[nu-1].locked=false;
    }
    crypto_wipe(&candidate,sizeof candidate);
    return finish(rc);
}
static enum identity_result edit(bool g,const char *name,const char *op,const char *value)
{
    struct identity_record *r=find(g,name);
    if(!r) return ID_UNKNOWN;
    if(r->id<1000) return ID_INVALID;
    if(eq(op,"delete")) {
        if(g) {
            for(unsigned i=1;i<nu;i++) if(identity_member(&users[i],r->id)) return ID_BUSY;
            unsigned k=(unsigned)(r-groups);
            for(;k+1<ng;k++) groups[k]=groups[k+1];
            --ng;
        } else {
            unsigned k=(unsigned)(r-users);
            for(;k+1<nu;k++) {users[k]=users[k+1];secrets[k]=secrets[k+1];}
            --nu;
        }
        return ID_OK;
    }
    if(eq(op,"rename")) {
        if(!valid_name(value)) return ID_INVALID;
        if(find(g,value)) return ID_EXISTS;
        copy(r->name,value);
        return ID_OK;
    }
    if(g) return ID_INVALID;
    if(eq(op,"-m")) return make_home(r);
    if(eq(op,"-L")) {r->locked=true;return ID_OK;}
    if(eq(op,"-U")) {
        if(!r->has_password) return ID_LOCKED;
        if(!home_state(r)) return ID_HOME;
        r->locked=false;
        return ID_OK;
    }
    struct identity_record *p=find(true,value);
    if(!p || !p->id) return ID_GROUP_MISSING;
    if(eq(op,"-g")) {
        for(unsigned k=0;k<EXTRA_GROUPS;k++) if(r->extra[k]==p->id) r->extra[k]=0;
        r->gid=p->id;
        return ID_OK;
    }
    if(eq(op,"-aG")) {
        if(identity_member(r,p->id)) return ID_EXISTS;
        for(unsigned k=0;k<EXTRA_GROUPS;k++) if(!r->extra[k]) {
            r->extra[k]=p->id;return ID_OK;
        }
        return ID_FULL;
    }
    if(eq(op,"-rG")) {
        for(unsigned k=0;k<EXTRA_GROUPS;k++) if(r->extra[k]==p->id) {
            r->extra[k]=0;return ID_OK;
        }
    }
    return ID_INVALID;
}
enum identity_result identity_edit(bool g,const char *name,const char *op,const char *value)
{
    enum identity_result result=load();
    return result==ID_OK?finish(edit(g,name,op,value)):result;
}
enum identity_result identity_password(const char *name,const char *password)
{
    if(!password || !*password) return ID_INVALID;
    enum identity_result result=load();
    if(result!=ID_OK) return result;
    struct identity_record *r=find(false,name);
    if(!r || !r->id) return finish(ID_INVALID);
    struct credential *s=&secrets[r-users];
    if(!account_salt(s->salt)) return finish(ID_ENTROPY);
    if(!crypto_derive(password,s->salt,s->hash)) return finish(ID_INVALID);
    r->has_password=true;
    return finish(ID_OK);
}

/* Chapter 6.13.8: never grant access using cached credential data. */
bool identity_verify(const char *name, const char *password)
{
    if (!name || !password || !*password || load()!=ID_OK) return false;
    const struct identity_record *u=find(false,name);
    bool ok=false;
    uint8_t result[CRYPTO_HASH_SIZE]={0};
    if (u && u->id>=1000 && !u->locked && u->has_password && home_state(u)) {
        const struct credential *s=&secrets[u-users];
        ok=crypto_derive(password,s->salt,result) &&
           crypto_equal(result,s->hash,sizeof result);
    }
    crypto_wipe(result,sizeof result);
    crypto_wipe(secrets,sizeof secrets);
    return ok;
}

enum identity_result identity_grant(const char *name, bool grant)
{
    enum identity_result status=load();
    if (status!=ID_OK) return status;
    struct identity_record *u=find(false,name);
    if (!u || !u->id) return finish(ID_UNKNOWN);
    u->sudo_allowed=grant;
    return finish(ID_OK);
}

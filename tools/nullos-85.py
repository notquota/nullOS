#!/usr/bin/env python3
"""NullOS 8.3-8.5 source installer. Run in a working 8.2 tree.
--check stages/compiles/tests privately; --test tests installed sources;
--undo build-backup-85-... restores only unmodified patched source files.
The demo command builds two signed releases. Use two unused increasing serials.
"""
from pathlib import Path
import sys,subprocess,shutil,tempfile,hashlib,json,os
K=Path('kernel/security')
S=Path('kernel/shell')
F=Path('kernel/fs')
T=Path('tools')
FILES=[S/'ast.inc',S/'npkg.inc',S/'repo.inc',S/'help.c',F/'directory.h',F/'directory.c',T/'npkg.py',T/'repo713.py']
NEW=[S/'lifecycle.inc']
def stop(msg): raise SystemExit(msg)
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def change():
    out={p:p.read_text() for p in FILES}
    if any(p.exists() for p in NEW): stop("Already installed or partial update. Use --test.")
    def replace(p,x,y):
        if out[p].count(x)!=1: stop("Expected 8.2 source near "+x[:36]+" in "+str(p))
        out[p]=out[p].replace(x,y)
    tool=T/'npkg.py'
    if digest(tool)!=BUILDER_SHA: stop("Modified 8.2 builder. Back up and merge changes first.")
    out[tool]=BUILDER
    relay=T/'repo713.py'
    replace(relay,'line=self.rfile.readline(32)','line=self.rfile.readline(64)')
    replace(relay,'        if q==b"INDEX": return self.index','''        if q.startswith(b"B "):
            match=re.fullmatch(rb"B ([a-z][a-z0-9-]{0,22}) ([0-9]{1,3})",q)
            require(match is not None,"bad block request")
            name=match[1].decode("ascii")
            require(name in self.rows and name!="system" and int(match[2])<272,"unknown block")
            return self.read(f"{name}.{int(match[2])}.blk",32737)
        if q==b"INDEX": return self.index''')
    # Clone NullFS's existing reverse-block allocator for *empty staging files*
    # only. Its normal buffered write path is unchanged.
    f=F/'directory.c'
    raw=out[f]
    block=raw[raw.index("bool nullfs_write_file("):raw.index("bool nullfs_list_dir(")]
    prototype="""bool nf_fill_empty(const char *path,uint32_t size,
    bool (*source)(void *,uint32_t,uint8_t *,uint32_t),void *ctx)"""
    block=prototype+'\n'+block[block.index('{'):]
    block=block.replace('if ((size && !buffer)','if (!source').replace('|| raw[0] != NULLFS_FILE','|| raw[0] != NULLFS_FILE || le32(raw+4) || le32(raw+8)')
    block=block.replace('    const uint8_t *input = buffer;','')
    block=block[:block.index('        for (uint32_t i = 0;')]+'''        if (!source(ctx,offset,data+4,end-offset)) {
            if (!nullfs_free_block(block)) ready=false;
            release(head);
            return false;
        }

'''+block[block.index('        if (!nullfs_write_block'):]
    if 'buffer' in block or 'le32(raw+4)' not in block: stop('Unexpected NullFS layout.')
    out[f]+='\n/* Staged input, in reverse 4092-byte block order. */\n'+block
    replace(F/'directory.h','#endif',prototype+';\n#endif')
    f=S/'npkg.inc'
    if digest(f)!=PKG_SHA: stop("Not the unmodified 8.2 package backend.")
    out[f]=out[f][:out[f].index('static void nlocal(')]+'\n#include "lifecycle.inc"\n'
    out[S/'lifecycle.inc']=LIFECYCLE
    f=S/'repo.inc'
    replace(f,'#include "npkg.inc"','#include "npkg.inc"\nstatic char cwd85[SHELL_PATH_CAPACITY] __attribute__((section(".data")))="/";')
    replace(f,'metric(c,"  bytes: ",be713(row+28));','metric(c,"  index object bytes: ",be713(row+28));')
    replace(f,'        if(install && n>=4 && be713(bytes713+4)==0x4e504b47){','''        if(is285(bytes713+4,n)){
            if(install) (void)plan85(c,cwd85,row,end+256,bytes713+4,n,false);
            else print_line(c,"NPKG2 manifest only. Use ast install NAME to stream files.");
            return;
        }
        if(install && n>=4 && be713(bytes713+4)==0x4e504b47){''')
    f=S/'ast.inc'
    replace(f,'    if(equal(arg,"install") || equal(arg,"verify") || equal(arg,"remove")){','''    copy_string(cwd85,cwd);
    if(equal(arg,"deps") || equal(arg,"installed") || (equal(arg,"upgrade") && *rest)){
        if(s->uid){print_line(c,"Root required.");return;}
        if(!nname(rest)){print_line(c,"Expected a package name.");return;}
        extra85(c,arg,rest,cwd);return;
    }
    if(equal(arg,"install") || equal(arg,"verify") || equal(arg,"remove")){''')
    replace(f,'AST 1.2  |  NullOS 8.2','AST 1.3  |  NullOS 8.5')
    replace(f,'    {"upgrade","upgrade","Verify release and show host ISO staging arguments."},','''    {"deps","deps NAME","List repository revision and direct requirements."},
    {"installed","installed NAME","Read installed revision and requirements offline."},
    {"upgrade","upgrade [NAME]","Upgrade named package or show system ISO staging details."},''')
    replace(S/'help.c','    {"Text","nano",','''    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Text","nano",''')
    return out

def test(root):
    import importlib.util,re,contextlib,io,base64,struct
    from types import SimpleNamespace
    def run(*cmd,**kw): subprocess.run(list(map(str,cmd)),cwd=root,check=True,timeout=90,**kw)
    def load(p):
        spec=importlib.util.spec_from_file_location(p.stem,p)
        obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj)
        return obj
    with tempfile.TemporaryDirectory(prefix='nullos85-test-') as work:
        w=Path(work)
        sys.path.insert(0,str(root/T))
        pkg=load(root/T/'npkg.py')
        relay=pkg.repo
        relay.parse(relay.DEMO)
        mod=bytes(int(x,16) for x in re.findall(r'0x([a-f0-9A-F]{2})',(root/K/'release_key.h').read_text()))
        if len(mod)!=256 or relay.MODULUS!=int.from_bytes(mod,'big'): stop('7.13 public keys disagree.')
        def reject(fn,*args):
            try: fn(*args)
            except ValueError: return
            stop('Test expected rejection.')
        for data in (b'1',b'x'*127,b'x'*128,b'x'*129,b'Y'*pkg.GROUP,bytes(range(256))*127):
            assert pkg.decompress(pkg.compress(data),len(data))==data
        reject(pkg.decompress,b'\1\xffA',3)
        reject(pkg.decompress,b'\1\x82',3)
        reject(pkg.graph85,{'a':{'b':1},'b':{'a':1}},{'a':1,'b':1})
        reject(pkg.graph85,{'a':{'b':3},'b':{}},{'a':1,'b':1})
        reject(pkg.pack2,'bad',1,{'../path':b''},{})
        print('PASS: codec boundaries, names, dependency graph checks',flush=True)
        common=['gcc','-std=c11','-Wall','-Wextra','-Werror','-m64','-Os','-mgeneral-regs-only']
        for f in [S/'commands.c',F/'directory.c',S/'help.c']:
            target=w/(f.stem+'.o')
            run(*common,'-mno-red-zone','-ffreestanding','-fno-pie','-fno-stack-protector','-c',f,'-o',target)
            if re.search(r'\s[bBC]\s',subprocess.check_output(['nm',target],text=True)): stop('Unexpected BSS: '+str(f))
        key=w/'test.pem'
        run('openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:2048','-out',key,stderr=subprocess.DEVNULL)
        hexkey=subprocess.check_output(['openssl','rsa','-in',key,'-noout','-modulus'],text=True).strip().split('=')[1]
        (w/'release_key.h').write_text('static const uint8_t modulus713[256]={'+','.join(map(str,bytes.fromhex(hexkey)))+'};\n')
        shutil.copyfile(root/K/'release.c',w/'release.c')
        src=Path(relay.__file__).read_text().replace(format(relay.MODULUS,'x'),hexkey.lower())
        (w/'relay.py').write_text(src)
        relay.__file__=str(w/'relay.py');relay.KEY=key;relay.MODULUS=int(hexkey,16)
        iso=w/'fake.iso';iso.write_bytes(bytes(32769)+b'CD001')
        old=w/'legacy.npkg'
        old.write_bytes(pkg.build("legacy",1,{"old":b"v1"}))
        with contextlib.redirect_stdout(io.StringIO()):
            pkg.bundle(8,iso,[old]);pkg.demo(9,iso)
        for i in [8,9,10]:
            mod=load(w/f'NullRepo-{i}.py')
            server=mod.Repo(SimpleNamespace(local=None,origin=None,mirror=None))
            d=w/str(i);d.mkdir();(d/'INDEX').write_bytes(server.serve(b'INDEX'))
            for name in server.rows:
                if name in ('system','hello'): continue
                req='GET '+name
                (d/req).write_bytes(server.serve(req.encode()))
            for part in mod.EXTRA8:
                if not part.endswith('.blk'):continue
                name,num,_=part.split('.')
                req=f'B {name} {num}';(d/req).write_bytes(server.serve(req.encode()))
            reject(server.serve,b'B ../bad 1')
        # Sign deliberately invalid graphs only with the isolated throwaway test key.
        def fixture(i,items):
            d=w/str(i);d.mkdir()
            msg=b'NUL7'+struct.pack('>I',i)
            for name,rev,deps in items:
                data=pkg.pack2(name,rev,{'x':b'replacement'},deps)
                _,_,meta,_,_,parts=pkg.unpack2(data)
                (d/('GET '+name)).write_bytes(meta)
                msg+=relay.ROW.pack(name.encode(),rev,len(meta),relay.sha(meta))
                for part,block in parts.items():
                    (d/('B '+name+' '+part.split('.')[1])).write_bytes(block)
            sig=subprocess.check_output(['openssl','dgst','-sha256','-sign',key],input=msg)
            (d/'INDEX').write_bytes(msg+sig)
        fixture(11,[('manual',1,{})]);fixture(12,[('manual',2,{})])
        fixture(13,[('manual',3,{'pages':3}),('pages',3,{'manual':3})])
        fixture(14,[('manual',3,{'pages':4}),('pages',3,{})])
        fixture(15,[('legacy',2,{})])
        (w/'test.c').write_text(TEST)
        run(*common,'-no-pie','-fdata-sections','-ffunction-sections','-Wl,--gc-sections','-I.',
            '-Ikernel/security',w/'test.c',w/'release.c',K/'crypto.c',F/'directory.c',F/'nullfs.c',F/'remove.c',F/'rootfs.c','-o',w/'suite')
        with (w/'scratch.img').open('wb') as fd: fd.truncate(96*1024**2)
        run(sys.executable,T/'format-nullfs.py',w/'scratch.img')
        subprocess.run([w/'suite'],cwd=w,check=True,timeout=90)
def restore(b,old):
    for p in FILES: shutil.copy2(b/p,p)
    for p in NEW:
        if p.exists(): p.unlink()

def main(args):
    sys.dont_write_bytecode=True
    if not __debug__: stop('Do not use python -O: tests require assertions.')
    root=Path.cwd()
    if any(not p.is_file() for p in FILES+[K/'release_key.h',T/'format-nullfs.py']):
        stop('Run at the root of your working 8.2 source tree, not a pre-8.2 checkout.')
    for p in FILES+NEW:
        if p.resolve()!=root/p: stop('Refusing symlink: '+str(p))
    if args==['--test']:
        if any(not p.is_file() for p in NEW): stop('Install first or use --check.')
        return test(root)
    if len(args)==2 and args[0]=='--undo':
        b=Path(args[1]).resolve()
        if b.parent!=root or not b.name.startswith('build-backup-85-'): stop('Wrong backup folder.')
        old,new=json.loads((b/'manifest.json').read_text())
        for p in FILES+NEW:
            if digest(p)!=new[str(p)] or digest(b/p)!=old[str(p)]: stop('Source or backup changed: '+str(p))
        restore(b,old)
        print('Previous sources restored. No VM data changed.');return
    if args not in ([],['--check']): stop('Use --check, --test, --undo BACKUP, or no options.')
    old={str(p):digest(p) for p in FILES+NEW}
    out=change()
    with tempfile.TemporaryDirectory(prefix='nullos85-') as td:
        stage=Path(td)
        shutil.copytree('kernel',stage/'kernel',symlinks=True)
        (stage/T).mkdir()
        shutil.copyfile(T/'format-nullfs.py',stage/T/'format-nullfs.py')
        for p,src in out.items():
            if (stage/p).resolve()!=stage/p: stop('Unexpected symlink.')
            (stage/p).write_text(src)
        test(stage)
        if args: print('Preflight passed. No source files changed.');return
        if any(digest(p)!=old[str(p)] for p in out): stop('Sources changed, stopping.')
        b=Path(tempfile.mkdtemp(prefix='build-backup-85-',dir='.'))
        for p in FILES:
            (b/p).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,b/p)
        (b/'manifest.json').write_text(json.dumps([old,{str(p):digest(stage/p) for p in out}]))
        try:
            for p in out: shutil.copyfile(stage/p,p)
        except BaseException:
            restore(b,old);raise
        print('NullOS 8.5 installed. Undo sources: python3 tools/nullos-85.py --undo',b.name)


BUILDER_SHA='65a8b3b08689c24ba3b8e6defb9ffcaed4c0e397bf219722289b3341a6cecb16'
PKG_SHA='2ca86ca010efe759785ce7ef7dd5a43b3d4e166401ebc64ee83be2ba96c55d93'
LIFECYCLE=r'''/* NPKG2: catalog authenticates the manifest and its table of block hashes.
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
    vga_write(tx85.c,"Staging ");vga_write(tx85.c,v->name);metric(tx85.c,"  bytes: ",v->total);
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
'''

BUILDER=r'''#!/usr/bin/env python3
"""NPKG2, flat data packages. V1 import retained. Example:
  python3 tools/npkg.py build docs 2 files docs.npkg --requires fonts:1
  python3 tools/npkg.py inspect docs.npkg
  python3 tools/npkg.py bundle 6 build-85/NullOS-8.5.iso fonts.npkg docs.npkg
  python3 tools/npkg.py demo 4 build-85/NullOS-8.5.iso
Use a higher catalog sequence each time. Never publish a new payload at
an old package revision. Run only a helper built by a trusted developer.
"""
import argparse, base64, hashlib, re, struct, subprocess, sys
from pathlib import Path
sys.dont_write_bytecode=True
import repo713 as repo

HEADER=struct.Struct(">4sI24sII")
ENTRY=struct.Struct(">48sI32s")
LIMIT=262144

def need(test,msg):
    if not test: raise ValueError(msg)

def valid(name,package):
    if package: return repo.name_ok(name) and name!="system"
    return bool(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.-]{0,46}",name))

def field(raw,package):
    name=raw.rstrip(b"\0").decode("ascii")
    need(valid(name,package),"unsafe name")
    return name

def parse(data):
    need(HEADER.size<=len(data)<=LIMIT,"bad package length")
    magic,v,raw,rev,num=HEADER.unpack_from(data)
    need(magic==b"NPKG" and v==1 and rev and 1<=num<=16,"bad package header")
    name=field(raw,True)
    pos=HEADER.size
    files={}
    for _ in range(num):
        need(len(data)-pos>=ENTRY.size,"short entry")
        key,n,digest=ENTRY.unpack_from(data,pos)
        pos+=ENTRY.size
        key=field(key,False)
        need(key not in files and n<=len(data)-pos,"duplicate file or invalid length")
        files[key]=data[pos:pos+n]
        need(repo.sha(files[key])==digest,"checksum mismatch: "+key)
        pos+=n
    need(pos==len(data),"trailing bytes")
    return name,rev,files

def build(name,revision,files):
    need(valid(name,True) and 0<revision<2**32,"bad name or revision")
    need(1<=len(files)<=16,"expected 1 to 16 files")
    data=bytearray(HEADER.pack(b"NPKG",1,name.encode(),revision,len(files)))
    for key,item in sorted(files.items()):
        need(valid(key,False),"unsupported filename: "+key)
        need(len(data)+ENTRY.size+len(item)<=LIMIT,"package exceeds 256 KiB")
        data+=ENTRY.pack(key.encode(),len(item),repo.sha(item))+item
    return bytes(data)

def source(f):
    need(not f.is_symlink() and f.is_file() and f.stat().st_size<=LIMIT,"invalid input: "+str(f))
    with f.open("rb") as reader: data=reader.read(LIMIT+1)
    need(len(data)<=LIMIT,"file too large")
    return data

# NPKG2: v1 header with format 2, be32 dependency count, (name,min rev)
# rows, then per-file (name, size, SHA-256 for each 32736 byte group).
# Packed groups follow in file order. Each has a be16 length + codec + data.
GROUP=4092*8
MAXDATA=8*1024*1024
DEP=struct.Struct(">24sI")
FILE=struct.Struct(">48sI")

def compress(raw):
    # PackBits variant. 0..127 = literal, 128..255 = repeat, low seven bits + 1.
    out=bytearray()
    literal=bytearray()
    def flush():
        if literal:
            out.append(len(literal)-1);out.extend(literal);literal.clear()
    i=0
    while i<len(raw):
        end=i+1
        while end<min(i+128,len(raw)) and raw[end]==raw[i]: end+=1
        if end-i>=3:
            flush();out.extend([127+end-i,raw[i]])
        else:
            for v in raw[i:end]:
                literal.append(v)
                if len(literal)==128: flush()
        i=end
    flush()
    return b"\1"+out if len(out)<len(raw) else b"\0"+raw

def decompress(block,n):
    need(1<len(block)<=GROUP+1 and 0<n<=GROUP,"invalid block")
    if block[0]==0:
        need(len(block)==n+1,"wrong length")
        return block[1:]
    need(block[0]==1,"unknown codec")
    out=bytearray();p=1
    while p<len(block):
        tag=block[p];p+=1
        k=(tag&127)+1
        need(k<=n-len(out),"output overflow")
        if tag&128:
            need(p<len(block),"short repeat")
            out.extend(block[p:p+1]*k);p+=1
        else:
            need(k<=len(block)-p,"short literal")
            out.extend(block[p:p+k]);p+=k
    need(len(out)==n,"truncated block")
    return bytes(out)

def pack2(name,rev,files,deps):
    need(valid(name,True) and 0<rev<2**32 and 1<=len(files)<=16,"invalid package")
    need(len(deps)<=8 and sum(map(len,files.values()))<=MAXDATA,"too many dependencies or data > 8 MiB")
    meta=bytearray(HEADER.pack(b'NPKG',2,name.encode(),rev,len(files))+struct.pack(">I",len(deps)))
    payload=bytearray()
    for dep,minimum in sorted(deps.items()):
        need(valid(dep,True) and dep!=name and 0<minimum<2**32,"invalid dependency")
        meta+=DEP.pack(dep.encode(),minimum)
    for leaf,raw in sorted(files.items()):
        need(valid(leaf,False),"invalid file: "+leaf)
        meta+=FILE.pack(leaf.encode(),len(raw))
        for i in range(0,len(raw),GROUP):
            part=raw[i:i+GROUP];meta+=repo.sha(part)
            enc=compress(part)
            payload+=struct.pack(">H",len(enc))+enc
    need(len(meta)<=10240,"manifest too large")
    return bytes(meta+payload)

def unpack2(blob):
    need(len(blob)>=44,"short header")
    magic,v,raw,rev,num=HEADER.unpack_from(blob)
    name=field(raw,True)
    count=int.from_bytes(blob[40:44],"big")
    need(magic==b'NPKG' and v==2 and rev and 1<=num<=16 and count<=8,"bad header")
    pos=44;deps={};files={};groups=[];total=0
    for _ in range(count):
        need(len(blob)-pos>=28,"short dependency")
        key,minimum=DEP.unpack_from(blob,pos);pos+=28
        dep=field(key,True)
        need(minimum and dep!=name and dep not in deps,"bad dependency")
        deps[dep]=minimum
    for _ in range(num):
        need(len(blob)-pos>=52,"short entry")
        key,n=FILE.unpack_from(blob,pos);pos+=52
        leaf=field(key,False);total+=n
        need(leaf not in files and total<=MAXDATA,"duplicate or oversized entry")
        files[leaf]=n
        for i in range(0,n,GROUP):
            need(len(blob)-pos>=32,"missing hash")
            groups.append((min(n-i,GROUP),blob[pos:pos+32]));pos+=32
    need(pos<=10240,"invalid manifest")
    meta=blob[:pos];parts={}
    for i,(n,h) in enumerate(groups):
        need(len(blob)-pos>=2,"missing group")
        size=int.from_bytes(blob[pos:pos+2],"big");pos+=2
        need(size<=len(blob)-pos,"missing group data")
        enc=blob[pos:pos+size];pos+=size
        need(repo.sha(decompress(enc,n))==h,"group checksum mismatch")
        parts[f"{name}.{i}.blk"]=enc
    need(pos==len(blob),"unexpected trailing bytes")
    return name,rev,meta,deps,files,parts

def read2(path,cap=MAXDATA+16384):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=cap,"bad input: "+str(path))
    with path.open('rb') as f: data=f.read(cap+1)
    need(len(data)<=cap,"oversized input")
    return data

def graph85(dependencies,revisions):
    done=set();active=set()
    def visit(name):
        if name in done: return
        need(name not in active,"dependency cycle: "+name)
        active.add(name)
        for dep,minimum in dependencies.get(name,{}).items():
            need(dep in dependencies and revisions[dep]>=minimum,f"{name} requires {dep}>={minimum} (include a v2 archive)")
            visit(dep)
        active.remove(name);done.add(name)
    for name in dependencies: visit(name)

def demo(serial,iso):
    need(2<=serial<2**32-1,"expected starting catalog sequence")
    for i in [serial,serial+1]:
        need(not (iso.parent/f"NullRepo-{i}.py").exists(),"choose two new catalog numbers")
    for version in [1,2]:
        # Mix incompressible binary data with compressible runs, not executable code.
        pattern=bytes(range(256))*128
        data=(pattern+bytes(32768))*6+bytes([version])
        base=pack2("pages",version,{"pages.dat":data,"version.txt":f"pages {version}\n".encode()}, {})
        book=pack2("manual",version,{"readme.txt":f"NullOS manual revision {version}\n".encode()},
                   {"pages":version})
        files=[]
        for name,payload in [('pages',base),('manual',book)]:
            f=iso.parent/f"{name}-{serial+version-1}.npkg"
            with f.open("xb") as stream: stream.write(payload)
            files.append(f)
        bundle(serial+version-1,iso,files)

def bundle(serial,iso,packages):
    need(2<=serial<2**32,"use a higher release number")
    need(iso.is_file() and iso.suffix.lower()==".iso" and 32774<=iso.stat().st_size<=repo.ISO_MAX,
         "expected a built NullOS ISO")
    need(re.fullmatch("[a-zA-Z0-9_.-]{1,100}",iso.name),"use a simple ISO filename")
    need(repo.KEY.is_file(),"original 7.13 signing key required; do not generate a replacement")
    output=iso.parent/("NullRepo-"+str(serial)+".py")
    need(not output.exists(),"output exists; use a new release number")
    data={"hello":repo.HELLO}
    revisions={"hello":serial}
    dependencies={};blocks={}
    for path in packages:
        item=read2(path)
        if item[:8]==b'NPKG\0\0\0\2':
            name,rev,item,deps,_,parts=unpack2(item)
            dependencies[name]=deps;blocks.update(parts)
        else: name,rev,_=parse(item)
        need(name not in data and len(data)<15,"name collision or too many packages")
        data[name]=item
        revisions[name]=rev
    graph85(dependencies,revisions)
    msg=b"NUL7"+struct.pack(">I",serial)
    for name,item in data.items():
        msg+=repo.ROW.pack(name.encode(),revisions[name],len(item),repo.sha(item))
    image=iso.read_bytes()
    need(image[32769:32774]==b"CD001","bad ISO")
    msg+=repo.ROW.pack(b"system",serial,len(image),repo.sha(image))
    sig=subprocess.check_output(["openssl","dgst","-sha256","-sign",repo.KEY],input=msg)
    repo.parse(msg+sig)
    src=Path(repo.__file__).read_text()
    prev=base64.b64encode(repo.DEMO).decode()
    need(src.count(prev)==1 and src.count("LOCAL_ISO=None")==1 and "EXTRA8={}" in src,
         "expected Chapter 8 relay template")
    extra={k+".bin":base64.b64encode(v).decode() for k,v in data.items() if k!="hello"}
    extra.update({k:base64.b64encode(v).decode() for k,v in blocks.items()})
    src=src.replace(prev,base64.b64encode(msg+sig).decode()).replace("LOCAL_ISO=None","LOCAL_ISO="+repr(iso.name))
    src=src.replace("EXTRA8={}","EXTRA8="+repr(extra))
    compile(src,str(output),"exec")
    with output.open("x") as f: f.write(src)
    print("Signed catalog",serial,"with",", ".join(data))
    print("Copy to Windows:",output,"and",iso)
    print("ISO SHA-256:",repo.sha(image).hex())

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=p.add_subparsers(required=True,dest="op")
    b=sub.add_parser("build")
    b.add_argument("name");b.add_argument("revision",type=int)
    b.add_argument("directory",type=Path);b.add_argument("output",type=Path)
    b.add_argument("--requires",action="append",default=[],metavar="NAME:MIN")
    sub.add_parser("inspect").add_argument("file",type=Path)
    for op in ("bundle","demo"):
        u=sub.add_parser(op);u.add_argument("serial",type=int);u.add_argument("iso",type=Path)
        if op=="bundle": u.add_argument("packages",type=Path,nargs="+")
    a=p.parse_args()
    if a.op=="demo": return demo(a.serial,a.iso)
    if a.op=="bundle": return bundle(a.serial,a.iso,a.packages)
    if a.op=="build":
        need(a.directory.is_dir() and not a.directory.is_symlink(),"expected flat directory")
        paths=list(a.directory.iterdir())
        need(1<=len(paths)<=16 and sum(x.stat().st_size for x in paths)<=MAXDATA,"1-16 files, total <=8 MiB")
        deps={}
        for spec in a.requires:
            name,sep,ver=spec.partition(':')
            need(sep and name not in deps and ver.isdecimal(),"use --requires name:minimum")
            deps[name]=int(ver)
        data=pack2(a.name,a.revision,{x.name:read2(x,MAXDATA) for x in paths},deps)
        with a.output.open("xb") as f: f.write(data)
    else: data=read2(a.file)
    if data[:8]==b'NPKG\0\0\0\1':
        name,rev,old=parse(data);deps={};files={k:len(v) for k,v in old.items()}
    else:
        name,rev,_,deps,files,_=unpack2(data)
    print(name,"revision",rev,"unpacked",sum(files.values()),"archive",len(data))
    for k,v in deps.items(): print("requires",k,">=",v)
    for k,n in files.items(): print("%8d  %s"%(n,k))
    print("SHA-256:",repo.sha(data).hex())

if __name__=="__main__":
    try: main()
    except (OSError,ValueError,subprocess.CalledProcessError) as e: sys.exit("npkg: "+str(e))
'''

TEST=r'''#define NULLOS_77_TEST 1
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "kernel/shell/commands.c"
#include "kernel/drivers/ata.h"
#include "kernel/fs/rootfs.h"
static FILE *disk;
uint32_t ata_sector_count(void){return 96*2048;}
bool ata_read_sector(uint32_t lba,void *out){
    assert(lba>=ATA_FS_START && lba<ata_sector_count());
    return !fseek(disk,lba*512L,SEEK_SET) && fread(out,512,1,disk)==1;
}
bool ata_write_sector(uint32_t lba,const void *in){
    assert(lba>=ATA_FS_START && lba<ata_sector_count());
    return !fseek(disk,lba*512L,SEEK_SET) && fwrite(in,512,1,disk)==1;
}
bool rtc_read(struct rtc_time *t){(void)t;return false;}
static char log713[2048];
static unsigned pos;
void vga_putc(struct vga_console *c,char x){
    (void)c;assert(pos<2047);log713[pos++]=x;log713[pos]=0;
}
void vga_write(struct vga_console *c,const char *text){while(*text)vga_putc(c,*text++);}
static unsigned busy,count713,broken;
unsigned socket_count(void){return busy;}
void socket_pump(void){}
void socket_close(unsigned slot){assert(!slot);busy=0;}
bool socket_done(unsigned slot,unsigned *n,const char **err){
    assert(!slot);*n=count713;*err=0;return true;
}
const char *socket_start(unsigned slot,IP ip,uint16_t port,const uint8_t *q,
                         unsigned n,uint8_t *out,unsigned cap){
    assert(!busy && !slot && ip==HOST713 && port==PORT713);
    extern unsigned current,raw85,rle85;
    assert(n && n<60 && q[n-1]=='\n');
    busy=1;
    char path[96],which[64]={0};
    memcpy(which,q,n-1);
    snprintf(path,sizeof path,"%u/%s",current,which);
    FILE *fp=fopen(path,"rb");
    if(!fp){fprintf(stderr,"Missing fixture %s\n",path);assert(0);}
    unsigned size=fread(out+4,1,cap-4,fp);
    assert(fgetc(fp)==EOF);fclose(fp);
    assert(size>0);
    count713=size+4;
    out[0]=size>>24;out[1]=size>>16;out[2]=size>>8;out[3]=size;
    if(!strncmp(which,"B ",2)){
        assert(size<=GROUP85+1);
        if(out[4]) rle85++;else raw85++;
        if(broken && !strcmp(which,"B manual 0")) out[count713-1]^=1;
    }
    return 0;
}
unsigned current=8,raw85,rle85;
static void clearLog(void){pos=0;log713[0]=0;}
static void expect(const char *s){
    if(!strstr(log713,s)){fprintf(stderr,"Expected [%s], got [%s]\n",s,log713);assert(0);}
    assert(!busy);clearLog();
}
static void refresh(void){
    char empty[4]="";
    assert(repo713(NULL,0,"update",empty));
    expect("catalog verified");
}
static void local(const char *name,bool remove,const char *result){
    nlocal(NULL,name,remove,"/root");expect(result);
}
static void upgrade(const char *name,const char *result){
    extra85(NULL,"upgrade",name,"/root");expect(result);
}
static void install(const char *name,const char *result){
    package713(NULL,name,true,false,false);expect(result);
}
static void mounted(void){
    assert(nullfs_mount() && nullfs_directory_init());
    nf_load();
}
int main(void){
    disk=fopen("scratch.img","r+b");assert(disk);
    mounted();assert(rootfs_init());
    refresh();install("legacy","Installed and verified");
    local("legacy",false,"all installed files verified");
    current=9;refresh();
    extra85(NULL,"deps","manual","/root");expect("pages >= 1");
    unsigned a,b;
    assert(nullfs_free_count(&a));
    broken=1;install("manual","Rolled back");
    assert(!exists85("/apps/pages") && !exists85("/apps/.stage-manual"));
    assert(nullfs_free_count(&b) && a==b);broken=0;
    install("manual","Installed manual revision 1");
    assert(raw85 && rle85);
    struct nullfs_entry e;
    assert(nullfs_lookup("/apps/pages/pages.dat",&e) && e.size==393217);
    mounted();
    local("manual",false,"all installed files verified");
    local("pages",true,"Required by manual");
    puts("PASS: v1 preservation, 393217-byte file, raw and compressed transfer, dependencies, remount");
    current=10;refresh();
    broken=1;upgrade("manual","Rolled back");broken=0;
    local("manual",false,"all installed files verified");
    assert(nsame("/apps/pages/version.txt","pages 1\n",8));
    assert(nullfs_write_file("/apps/manual/readme.txt","local",5));
    upgrade("manual","Changed or missing");
    assert(nsame("/apps/manual/readme.txt","local",5));
    const char *title="NullOS manual revision 1\n";
    assert(nullfs_write_file("/apps/manual/readme.txt",title,strlen(title)));
    extra85(NULL,"upgrade","manual","/apps/manual");expect("Leave the package");
    upgrade("manual","Installed manual revision 2");
    assert(nsame("/apps/pages/version.txt","pages 2\n",8));
    upgrade("manual","Already current");
    mounted();local("manual",false,"verified");
    local("legacy",false,"verified");
    puts("PASS: failed transfer rollback, edited-file guard, 1->2 dependency upgrade, restart");
    current=11;refresh();upgrade("manual","downgrade refused");
    current=12;refresh();upgrade("manual","Conflicting payload");
    current=13;refresh();upgrade("manual","Dependency cycle");
    current=14;refresh();upgrade("manual","Missing dependency");
    current=15;refresh();upgrade("legacy","Installed legacy revision 2");
    local("legacy",false,"verified");
    local("manual",true,"Removed verified");
    local("pages",true,"Removed verified");
    local("legacy",true,"Removed verified");
    assert(!exists85("/apps/pages") && !exists85("/var/lib/packages/npkg-manual"));
    puts("PASS: downgrade, revision conflicts, cycle and minimum-version rejection, v1 upgrade, removal");
    fclose(disk);return 0;
}
'''

if __name__=='__main__':
    try: main(sys.argv[1:])
    except (OSError,ValueError,subprocess.CalledProcessError,subprocess.TimeoutExpired) as e: stop('Chapter 8 stopped: '+str(e))

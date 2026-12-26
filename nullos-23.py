#!/usr/bin/env python3
"""NullOS 23. Run in a trusted NullOS 14.4 checkout.
Default installs source changes. --check tests a temporary copy.
--build 23 installs and builds using your existing local signing key.
--personalize OLD.vdi NEW.vdi creates a private disk copy for automatic TLS
seeding. Power off first. Use only a standalone disk with no snapshots.
Use the serial 23 ISO with an older personalized disk on every boot.
"""
import argparse,hashlib,os,shutil,struct,subprocess as sp,sys,tempfile,zipfile
from pathlib import Path

def need(ok,msg):
    if not ok: raise ValueError(msg)

def run(*args,**kw):
    sp.run(args,check=True,**kw)

def patch(root,blob,apply=False):
    cmd=['git','apply','--whitespace=nowarn']
    def check(*flags):
        return sp.run(cmd+['--check',*flags,'-'],cwd=root,input=blob,stderr=sp.PIPE)
    if check('--reverse').returncode==0:return False
    r=check()
    need(not r.returncode,r.stderr.decode())
    if apply:sp.run(cmd+['-'],cwd=root,input=blob,check=True)
    return True

def personalize(src,dst):
    """Copy a powered-off standalone VDI. Never modify the source disk."""
    import secrets,uuid
    need(src.is_file() and not dst.exists(),'Use a standalone VDI and a new destination name.')
    with src.open('rb') as f, tempfile.NamedTemporaryFile(dir=dst.parent) as tmp:
        before=os.fstat(f.fileno())
        h=f.read(512)
        need(len(h)==512 and struct.unpack_from('<4I',h,64)==(0xbeda107f,65537,400,1)
             and not any(h[424:456]),'Expected a standalone dynamic VDI without snapshots.')
        table,base=struct.unpack_from('<II',h,340)
        capacity,block,extra,count,used=struct.unpack_from('<Q4I',h,368)
        need(block==1048576 and not extra and 64<count<=131072 and 0<used<=count
             and capacity==count*block and 512<=table and table+4*count<=base
             and base+used*block<=before.st_size,'Unsupported VDI geometry.')
        f.seek(table)
        entries=struct.unpack('<%dI'%count,f.read(count*4))
        def offset(index):
            b=entries[index]
            need(b<used and entries.count(b)==1,'Invalid or shared VDI block.')
            return base+b*block
        start=offset(0)
        f.seek(offset(64))
        need(f.read(8)==b'NULLFS01','Missing NullFS.')
        f.seek(start+33*512)
        marker=f.read(512)
        need(marker[:8]==b'NULVDI11','Expected a NullOS A/B disk.')
        old=f.read(512)
        need(old==bytes(512) or old[:16]==b'NULRNG23'+marker[8:16],
             'Reserved sector in use. Refusing to replace it.')
        f.seek(0)
        shutil.copyfileobj(f,tmp,1024*1024)
        after=os.fstat(f.fileno())
        need((after.st_mtime_ns,after.st_size)==(before.st_mtime_ns,before.st_size),
             'Source changed. Power off the VM first.')
        tmp.seek(392)
        tmp.write(uuid.uuid4().bytes_le+uuid.uuid4().bytes_le)
        data=b'NULRNG23'+marker[8:16]+secrets.token_bytes(32)
        tmp.seek(start+34*512)
        tmp.write((data+hashlib.sha256(data).digest()).ljust(512,b'\0'))
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name,dst)
    print('Private VDI created. Keep it private and re-personalize after restoring snapshots.')

def build(stage,serial,target):
    key=Path.home()/'.config/nullos/release713.pem'
    need(key.is_file(),'Missing local signing key '+str(key))
    pub=sp.check_output(['openssl','rsa','-in',key,'-modulus','-noout']).decode().strip().split('=')[1]
    need(len(pub)==512,'Expected RSA-2048')
    os.chdir(stage)
    sys.path.insert(0,str(stage/'tools'))
    sys.dont_write_bytecode=True
    import repo713 as repo
    need(int(pub,16)==repo.MODULUS,'Key mismatch. Check release713.pem.')
    repo.KEY=key
    print('Local signing key',key,flush=True)
    out=stage/'out'
    out.mkdir()
    os.environ.update(NULLOS_BUILD_SERIAL=str(serial),PYTHONDONTWRITEBYTECODE='1')
    run('bash','tools/build.sh',out,'1024')
    name='NullOS-'+str(serial)
    run('bash','tools/build-iso.sh',out/'boot/nullos.img',out/(name+'.iso'))
    for script in ['compat/packages','ch9/build','npy/build']:
        run('bash','userspace/'+script+'.sh',out,str(serial))
    for script in ['packages143','formats143']:
        run(sys.executable,'tools/'+script+'.py',out,str(serial))
    kernel=(out/'kernel.bin').read_bytes()
    need(kernel[2:10]==b'NULK0011','Wrong kernel ABI')
    data=struct.pack('<8sII',b'NULKIMG1',len(kernel),sum(kernel)&0xffffffff)+kernel
    payload=out/'system.img'
    payload.write_bytes(data+bytes(-len(data)%512))
    import publish144,feed141,disk11
    packages=[out/(p+'.npkg') for p in 'lxutils gitmini posix9 npy pkgstore formats'.split()]
    src=publish144.publish(serial,payload,packages,envelope=True)
    disk11.build(out,payload)
    personalize(out/'NullOS-11.vdi',out/(name+'.vdi'))
    dest=out/'updates'
    feed141.write_feed(src,dest,{})
    for leaf,b in feed141.assemble(src).items():
        need((dest/leaf).read_bytes()==b,'Feed mismatch '+leaf)
    archive=out/(name+'-updates.zip')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(dest.iterdir()):z.write(path,'updates/'+path.name)
    target.mkdir()
    for item in [archive,dest,out/(name+'.vdi'),out/(name+'.iso')]:
        shutil.move(str(item),target/item.name)
    print('Verified release in',target)

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    group=cli.add_mutually_exclusive_group()
    for flag in ['check','show','undo']:group.add_argument('--'+flag,action='store_true')
    group.add_argument('--build',type=int,metavar='SERIAL')
    group.add_argument('--personalize',nargs=2,type=Path,metavar=('INPUT','OUTPUT'))
    group.add_argument('--seed',action='store_true',help='Generate a private one-time seed locally on your trusted host')
    a=cli.parse_args()
    if a.personalize:personalize(*a.personalize);return
    if a.seed:
        import secrets
        print(secrets.token_hex(32))
        return
    root=Path.cwd()
    need(hashlib.sha256(COMPAT+FIX+TLS+AUTO).hexdigest()==HASH,'Installer damaged')
    if a.show:sys.stdout.buffer.write(COMPAT+FIX+TLS+AUTO);return
    need(Path('tools/build-144.sh').is_file(),'Run at NullOS 14.4 repository root')
    if a.undo:
        need(not patch(root,AUTO),'Fix not installed')
        sp.run(['git','apply','--reverse','-'],input=AUTO,check=True)
        print('Removed automatic seeding. Serial 22 changes retained.')
        return
    serial=a.build
    if serial is not None:
        index=Path('updates/index').read_bytes()
        need(index[:4]==b'N141' and index[8:12]==b'NUL7','Unknown feed')
        need(max(23,int.from_bytes(index[12:16],'big')+1)<=serial<2**32,'Choose an unused serial above the current index, minimum 23')
        target=root/('release-'+str(serial))
        need(not target.exists(),'Output already exists '+str(target))
        run(sys.executable,'tools/formats143.py','--check')
    changes=[p for p in [COMPAT,FIX,TLS,AUTO] if patch(root,p)]
    with tempfile.TemporaryDirectory(prefix='nullos23-') as temp:
        stage=Path(temp).resolve()
        for name in ['kernel','tools','userspace','boot','packages','firmware']:
            if not Path(name).exists() and name=='firmware':continue
            shutil.copytree(name,stage/name,ignore=shutil.ignore_patterns('*.pem','__pycache__','*.iso','*.img','*.bundle','*.vdi'))
        for p in changes:patch(stage,p,True)
        for t in ['813','9','143','144']:
            run(sys.executable,'-B','tools/test-'+t+'.py',cwd=stage,env=dict(os.environ,PYTHONOPTIMIZE='0'))
        if a.check:print('Tests passed. Sources unchanged.');return
        if changes:sp.run(['git','apply','--whitespace=nowarn','-'],input=b''.join(changes),check=True)
        print('Sources installed.',flush=True)
        if serial is not None:
            try:build(stage,serial,target)
            finally:os.chdir(root)


COMPAT=r'''diff --git a/kernel/process/compat813.inc b/kernel/process/compat813.inc
index cf77425..6493a0e 100644
--- a/kernel/process/compat813.inc
+++ b/kernel/process/compat813.inc
@@ -138,6 +138,24 @@ static int64_t fork9(struct user_frame *f)
     }
     return -11;
 }
+/* Keep the same capabilities and per-call budget as scalar I/O. */
+static int64_t vector_io(struct desc9 *d,uint64_t vec,uint64_t count,bool write)
+{
+    if(count>1024) return -22;
+    int64_t total=0;
+    for(unsigned i=0;i<count && total<512;i++){
+        uint64_t pair[2];
+        if(!ops.read(active->space,vec,pair,sizeof pair)) return total?total:-14;
+        vec+=sizeof pair;
+        if(!pair[1]) continue;
+        uint64_t left=512-total;
+        int64_t n=rw9(d,pair[0],pair[1]<left?pair[1]:left,write);
+        if(n<0) return total?total:n;
+        total+=n;
+        if((uint64_t)n<pair[1]) break;
+    }
+    return total;
+}
 static int64_t lx_call(struct user_frame *f)
 {
     uint64_t nr=f->rax,a=f->rdi,b=f->rsi,c=f->rdx;
@@ -165,6 +183,16 @@ static int64_t lx_call(struct user_frame *f)
         const uint16_t dims[4]={25,80,0,0};
         return copyout813(active->space,c,dims,8)?0:-14;
     }
+    case 17:case 18:{
+        if(!d) return -9;
+        if(d->kind!=FILE9) return -29;
+        if(f->r10>INT64_MAX) return -22;
+        /* A positional operation must leave all dup/fork offsets intact. */
+        struct desc9 local=*d;
+        local.pos=f->r10;
+        return rw9(&local,b,c,nr==18);
+    }
+    case 19:case 20:return d?vector_io(d,b,c,nr==20):-9;
     case 22:case 293:{
         if(nr==293 && (b&~UINT64_C(0x80800))) return -22;
         if(refs9(PR9) || refs9(PW9)) return -24;
@@ -195,6 +223,18 @@ static int64_t lx_call(struct user_frame *f)
         int64_t id=ch->info.id;
         ops.destroy(ch->space);*ch=(struct task){0};active->child=0;return id;
     }
+    case 63:{
+        static const char uts[6][65]={"NullOS","localhost","14.4","NullCompat","x86_64",""};
+        return copyout813(active->space,a,uts,sizeof uts)?0:-14;
+    }
+    case 72: /* fcntl */
+        if(!d) return -9;
+        if(b==3) return d->kind==CON9 || d->kind==PW9?1:d->flags&~UINT64_C(0x80240);
+        if(b!=0 || c>=FD9) return -22;
+        for(unsigned i=c;i<FD9;i++) if(!active->fd[i]){
+            active->fd[i]=d;d->refs++;return i;
+        }
+        return -24;
     case 110:return active->parent;
     case 257:return (int32_t)a==-100?lx_open(b,c):-9;
     case 262:
diff --git a/kernel/process/native.c b/kernel/process/native.c
index 7e51d7f..c077953 100644
--- a/kernel/process/native.c
+++ b/kernel/process/native.c
@@ -196,13 +196,15 @@ bool stack89(const struct args89 *a,const struct user_backend *b,void *space,uin
 }
 
 /* Explicit opt-in Linux ABI: no interpreter, TLS, init arrays, dynamic
- * dependencies or relocations. Only inert linker metadata is accepted. */
+ * dependencies or symbol binding. Only local R_X86_64_RELATIVE fixups. */
 bool linux813(const void *image,size_t n,const struct user_backend *b,void *space,struct info89 *out)
 {
     const uint8_t *p=image;
     if(!p || !out || n>512*1024 || !elf_parse_pie(p,n,&app89.plan,USER_BASE,false)) return false;
     app89.data=p;app89.bias=USER_BASE;
     bool found=false;
+    uint64_t rela=0,size=0,entsize=0,count=0;
+    unsigned seen=0;
     for(unsigned i=0;i<le89(p+56,2);i++){
         const uint8_t *h=p+le89(p+32,8)+56*i;
         if(le89(h,4)!=2) continue;
@@ -215,12 +217,44 @@ bool linux813(const void *image,size_t n,const struct user_backend *b,void *spac
         for(unsigned j=0;j<len;j+=16){
             uint64_t tag=le89(d+j,8),value=le89(d+j+8,8);
             if(!tag){end=true;break;}
+            if((tag>=7 && tag<=9) || tag==0x6ffffff9){
+                unsigned bit=tag==0x6ffffff9?8u:1u<<(tag-7);
+                if(seen&bit) return false;
+                seen|=bit;
+                if(tag==7) rela=value;
+                else if(tag==8) size=value;
+                else if(tag==9) entsize=value;
+                else count=value;
+                continue;
+            }
             if(tag==4 || tag==5 || tag==6 || tag==10 || tag==11 || tag==0x6ffffef5) continue;
-            if((tag==21 && !value) || (tag==0x6ffffffb && value==0x8000000)) continue;
+            /* Eager binding is already enforced for all admitted fixups.
+             * Allow DF_BIND_NOW and DF_1_NOW, but no other new flags. */
+            if((tag==21 && !value) || (tag==24 && !value) ||
+               (tag==30 && value==8) ||
+               (tag==0x6ffffffb && (value==0x8000000 || value==0x8000001))) continue;
             return false;
         }
         if(!end) return false;
     }
+    const uint8_t *table=0;
+    if(seen){
+        if((seen&7)!=7 || entsize!=24 || !size || size%24 ||
+           size>512*24 || count>size/24) return false;
+        table=view89(&app89,rela,size);
+        if(!table) return false;
+        for(unsigned i=0;i<size;i+=24){
+            uint64_t dst=le89(table+i,8);
+            if(le89(table+i+8,8)!=8 || (dst&7) ||
+               !region89(&app89,dst,8,USER_W,false) ||
+               !region89(&app89,le89(table+i+16,8),1,USER_R,false)) return false;
+        }
+    }
     *out=(struct info89){.entry=app89.plan.entry};
-    return map89(&app89,b,space);
+    if(!map89(&app89,b,space)) return false;
+    if(b) for(unsigned i=0;i<size;i+=24){
+        uint64_t value=USER_BASE+le89(table+i+16,8);
+        if(!b->load(space,USER_BASE+le89(table+i,8),&value,8)) return false;
+    }
+    return true;
 }
diff --git a/kernel/shell/native89.inc b/kernel/shell/native89.inc
index e82359f..d479cf3 100644
--- a/kernel/shell/native89.inc
+++ b/kernel/shell/native89.inc
@@ -81,7 +81,7 @@ static void exec143(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool
     if(detect && (packed || (image && ancestor("/apps",path))))
         compat=linux813(data,n,0,0,&info);
     if(!(compat?linux813:native89)(data,n,0,0,&info)){
-        print_line(c,compat?"NullCompat: expected relocation-free Linux x86-64 PIE.":"Unsupported NullOS ELF or unresolved import.");goto done;
+        print_line(c,compat?"NullCompat needs static Linux x86-64 PIE. Only relative fixups supported.":"Unsupported NullOS ELF or unresolved import.");goto done;
     }
     if(probe){
         print_line(c,compat?"NullCompat | x86-64 static PIE":info.dynamic?"ELF64 x86-64 PIE  |  libnull.so":"ELF64 x86-64 static");
diff --git a/packages/README.md b/packages/README.md
index f83eed4..8499b67 100644
--- a/packages/README.md
+++ b/packages/README.md
@@ -9,3 +9,20 @@ The builder validates the archive, selects the member and signs both the
 original archive and an NPKG copy of the selected member. No maintainer
 scripts, links or automatic dependency installation. Existing ELF limits
 apply. Only package inputs you intend to distribute should be placed here.
+
+## Multiple executable entries
+
+An archive may also name up to 16 regular executable members with distinct
+basenames, for example in packages/entries.json
+
+    {"tools.pkg.tar.zst":["usr/bin/view","usr/bin/probe"]}
+
+Select by basename with `pkg run tools.pkg.tar.zst --entry view`. The default
+is the first ELF by sorted basename. The included Debian example supports
+`pkg run lxutils.deb --entry nview --file /apps/npy/demo.py`.
+
+The archive and companion must each fit in 1 MiB. Each executable must fit
+in 512 KiB. NullCompat accepts static x86-64 Linux PIE with up to 512 local
+R_X86_64_RELATIVE fixups targeting writable memory. It has no Linux dynamic
+linker, shared library search, or TLS runtime. Passing the build-time ELF
+header check does not guarantee that an executable can launch.
diff --git a/tools/checks143.inc b/tools/checks143.inc
index 1928e3a..2807b3e 100644
--- a/tools/checks143.inc
+++ b/tools/checks143.inc
@@ -52,6 +52,8 @@ int main(void){
     launchTest143("test.tar.gz","probe","");
     launchTest143("test.tar.xz","probe","");
     launchTest143("test.pkg.tar","probe","");
+    launchTest143("test.pkg.tar","view","--entry view");
+    launchTest143("lxutils.deb","nview","--entry nview");
     launchTest143("gitmini.pkg.tar.gz","hash-object","");
     launchTest143("npy.npkg","python2","--entry python2 --file /apps/npy/demo.py");
     Info85 v;
diff --git a/tools/packages143.py b/tools/packages143.py
index 6c272be..95558eb 100644
--- a/tools/packages143.py
+++ b/tools/packages143.py
@@ -5,9 +5,13 @@ import npkg,npkg_import
 from npkg import need
 SUFFIXES=('.deb',)+tuple('.tar'+ext for ext in npkg_import.EXT)
 def archive(src,member,rev,tag):
-    files=npkg_import.select(src,[member])
-    elf=next(iter(files.values()))
-    need(elf.startswith(b'\x7fELF\x02\x01') and len(elf)<=524288,'choose a supported ELF64 executable')
+    members=[member] if isinstance(member,str) else member
+    need(isinstance(members,list) and all(isinstance(m,str) for m in members),
+         'expected a member path or list for '+src.name)
+    files=npkg_import.select(src,members)
+    for leaf,elf in files.items():
+        need(64<=len(elf)<=524288 and elf.startswith(b'\x7fELF\x02\x01') and
+             elf[18:20]==b'\x3e\x00','expected x86-64 ELF up to 512 KiB: '+leaf)
     return npkg.pack2(tag,rev,files,{})
 def build(out,rev,root=Path('packages')):
     config=root/'entries.json'
@@ -24,12 +28,12 @@ def build(out,rev,root=Path('packages')):
             name,_,_,_,_,_=npkg.unpack2(raw)
             need(name!='pkgstore','recursive store')
         else:
-            need(src.name.endswith(SUFFIXES) and isinstance(member,str),'missing archive member for '+src.name)
+            need(src.name.endswith(SUFFIXES) and member is not None,'missing archive member for '+src.name)
             add(src.name+'.npkg',archive(src,member,rev,'archive'+str(len(files))))
         add(src.name,raw)
     for pkg in ('lxutils','gitmini','posix9','npy'):
         include(out/(pkg+'.npkg'))
-    include(out/'lxutils.deb','usr/bin/lprobe')
+    include(out/'lxutils.deb',['usr/bin/lprobe','usr/bin/nview'])
     include(out/'gitmini.pkg.tar.gz','usr/bin/hash-object')
     for f in sorted(root.iterdir()):
         if f.suffix=='.npkg':include(f)
diff --git a/tools/test-143.py b/tools/test-143.py
index 9a3f79b..1275d3c 100644
--- a/tools/test-143.py
+++ b/tools/test-143.py
@@ -15,7 +15,12 @@ def suite(t):
         with tarfile.open(root/leaf,mode) as a:
             if suffix=='pkg.tar':a.add(d/'arch/.PKGINFO',arcname='.PKGINFO')
             a.add(d/'lprobe',arcname='bin/probe')
-        files[leaf]='bin/probe'
+            a.add(d/'nview',arcname='bin/view')
+        files[leaf]=['bin/probe','bin/view']
+        blob=packages143.archive(root/leaf,files[leaf],17,'multi')
+        assert set(npkg.unpack2(blob)[4])=={'probe','view'}
+    deb=packages143.archive(d/'lxutils.deb',['usr/bin/lprobe','usr/bin/nview'],17,'multi')
+    assert set(npkg.unpack2(deb)[4])=={'lprobe','nview'}
     (root/'entries.json').write_text(json.dumps(files))
     (root/'extra.npkg').write_bytes((d/'lxutils.npkg').read_bytes())
     packages143.build(d,17,root)
diff --git a/tools/test-813.py b/tools/test-813.py
index 4f7259e..4ed033f 100644
--- a/tools/test-813.py
+++ b/tools/test-813.py
@@ -49,7 +49,16 @@ def suite(d):
     run('gcc','-std=c11','-Os','-Wall','-Wextra','-Werror','-I.','-no-pie','-Wl,-z,noexecstack',
         'userspace/compat/model.c','kernel/process/elf.c','kernel/process/native.c',
         'kernel/process/user_task.c',d/'libnull.so.blob.o','-o',d/'model')
-    run(d/'model',probe,git,view,d/'nread')
+    run('gcc','-m64','-c','userspace/compat/relative.S','-o',d/'relative.o')
+    for binding in ('lazy','now'):
+        print('Checking static PIE with -z '+binding,flush=True)
+        run('ld','-m','elf_x86_64','-pie','--no-dynamic-linker','--hash-style=sysv',
+            '-z','noexecstack','-z','separate-code','-z','max-page-size=4096',
+            '-z',binding,'--build-id=none','-e','_start','-o',d/'relative',d/'relative.o')
+        run(d/'model',probe,git,view,d/'nread',d/'relative')
+    # Also exercise the build host's default static PIE configuration.
+    run('gcc','-nostdlib','-static-pie','-Wl,--build-id=none','userspace/compat/relative.S','-o',d/'relative')
+    run(d/'model',probe,git,view,d/'nread',d/'relative')
 
 if __name__=='__main__':
     if not __debug__:sys.exit("Use normal Python, not -O")
diff --git a/userspace/ch9/model.c b/userspace/ch9/model.c
index 35f0916..247db49 100644
--- a/userspace/ch9/model.c
+++ b/userspace/ch9/model.c
@@ -57,6 +57,21 @@ void user_session_enter(const struct user_frame *f){
     assert(read_user(current,buf,page,4) && !memcmp(page,"note",4));
     assert(call(5,3,buf,0)==0);
     uint64_t st[18];assert(read_user(current,buf,st,sizeof st) && st[6]==4);
+    assert(call(63,buf,0,0)==0 && read_user(current,buf+260,page,7) && !memcmp(page,"x86_64",7));
+    assert(call(72,3,0,7)==7 && call(72,7,3,0)==2);
+    assert(call(17,7,buf,2)==2 && read_user(current,buf,page,2) && !memcmp(page,"no",2));
+    assert(call(18,7,addr,2)==2 && call(8,3,0,1)==4);
+    assert(call(3,7,0,0)==0 && call(17,1,buf,1)==-29);
+    uint64_t vec[]={addr,2,addr+2,2};
+    assert(live_write(current,buf,vec,sizeof vec));
+    assert(call(8,3,0,0)==0 && call(20,4,buf,2)==4);
+    assert(live_write(current,addr,"xxxx",4));
+    assert(call(8,4,0,0)==0 && call(19,3,buf,2)==4);
+    assert(read_user(current,addr,page,4) && !memcmp(page,"note",4));
+    assert(call(19,3,buf,1025)==-22 && call(20,4,0,1)==-14);
+    vec[2]=0;
+    assert(live_write(current,buf,vec,sizeof vec));
+    assert(call(8,3,0,0)==0 && call(20,3,buf,2)==2);
     assert(call(8,4,OUT9,0)==OUT9 && call(1,4,buf,1)==-27);
     assert(call(3,3,0,0)==0 && call(3,4,0,0)==0);
     assert(call(22,opcode,0,0)==-14);
diff --git a/userspace/compat/model.c b/userspace/compat/model.c
index 772e440..05f48e6 100644
--- a/userspace/compat/model.c
+++ b/userspace/compat/model.c
@@ -1,3 +1,4 @@
+#include <elf.h>
 #include <assert.h>
 #include <stdio.h>
 #include <stdlib.h>
@@ -113,8 +114,31 @@ void user_session_enter(const struct user_frame *frame){
     f.rip=opcode;f.rax=60;f.rdi=rc;assert(!user_task_fault(&f,6) && !active);
 }
 int main(int argc,char **argv){
-    assert(argc==5);
+    assert(argc==6);
     struct user_backend ops={mk,drop,map,load,rd,activate,pc,tick};
+    /* Inspect the controlled test fixture, then corrupt its relocation. */
+    FILE *fixture=fopen(argv[5],"rb");assert(fixture);
+    static _Alignas(8) unsigned char pie[65536];
+    size_t size=fread(pie,1,sizeof pie,fixture);fclose(fixture);
+    Elf64_Ehdr *eh=(void*)pie;
+    Elf64_Shdr *sh=(void*)(pie+eh->e_shoff);
+    Elf64_Rela *rel=NULL;
+    for(unsigned i=0;i<eh->e_shnum;i++) if(sh[i].sh_type==SHT_RELA){
+        assert(sh[i].sh_size==sizeof *rel);
+        rel=(void*)(pie+sh[i].sh_offset);
+    }
+    struct info89 info;
+    assert(rel && linux813(pie,size,&ops,mk(),&info));
+    uint64_t ref;
+    memcpy(&ref,ptr(USER_BASE+rel->r_offset,8),8);
+    assert(!strcmp(ptr(ref,9),"relative"));
+    drop(maps);
+    rel->r_info=R_X86_64_GLOB_DAT;
+    assert(!linux813(pie,size,NULL,NULL,&info));
+    rel->r_info=R_X86_64_RELATIVE;
+    rel->r_offset=0;
+    assert(!linux813(pie,size,NULL,NULL,&info));
+    puts("PASS: PIE relative pointer, rejected symbol binding and read-only target");
     user_set_copyout813(copyout);
     assert(user_tasks_init(&ops));
     for(app=0;app<=4;app++){
diff --git a/userspace/compat/relative.S b/userspace/compat/relative.S
new file mode 100644
index 0000000..a28e8cb
--- /dev/null
+++ b/userspace/compat/relative.S
@@ -0,0 +1,17 @@
+/* Loader fixture. The pointer is unusable until the PIE has been rebased. */
+.section .data
+pointer: .quad message
+.section .rodata
+message: .asciz "relative"
+.text
+.global _start
+_start:
+    mov pointer(%rip),%rsi
+    mov $1,%eax
+    mov $1,%edi
+    mov $8,%edx
+    syscall
+    xor %edi,%edi
+    mov $60,%eax
+    syscall
+.section .note.GNU-stack,"",@progbits
'''.encode()

FIX=r'''diff --git a/kernel/security/account.c b/kernel/security/account.c
index c1c47fc..3ef6e19 100644
--- a/kernel/security/account.c
+++ b/kernel/security/account.c
@@ -190,7 +190,7 @@ enum account_result account_create_root(
     enum account_result result =
         ACCOUNT_STORAGE_ERROR;
 
-    if (!crypto_random_salt(record + 8)) {
+    if (!account_salt(record + 8)) {
         result = ACCOUNT_NO_ENTROPY;
     } else if (
         crypto_derive(
@@ -296,7 +296,7 @@ enum account_result account_update_root(
     enum account_result result =
         ACCOUNT_STORAGE_ERROR;
 
-    if (!crypto_random_salt(record + 8)) {
+    if (!account_salt(record + 8)) {
         result = ACCOUNT_NO_ENTROPY;
 
     } else if (
diff --git a/kernel/security/crypto.c b/kernel/security/crypto.c
index 5280b3a..c9b28df 100644
--- a/kernel/security/crypto.c
+++ b/kernel/security/crypto.c
@@ -302,3 +302,29 @@ void sha713(const uint8_t *p,unsigned size,uint8_t out[32])
     if(n==128) sha_block(state,tail+64);
     for(unsigned i=0;i<32;i++) out[i]=(uint8_t)(state[i/4]>>(24-8*(i%4)));
 }
+
+/* Public password salts only. Never substitute this for TLS randomness.
+ * Mix the timing of interactive input, never the actual key values. */
+static uint8_t timing_state[32] __attribute__((section(".data")))={0};
+static unsigned samples __attribute__((section(".data")))=0;
+void account_key_timing(void)
+{
+    uint32_t lo,hi;
+    __asm__ volatile("rdtsc":"=a"(lo),"=d"(hi));
+    uint8_t input[40];
+    for(unsigned i=0;i<32;i++) input[i]=timing_state[i];
+    for(unsigned i=0;i<4;i++){
+        input[32+i]=lo>>(8*i);
+        input[36+i]=hi>>(8*i);
+    }
+    sha713(input,sizeof input,timing_state);
+    if(samples<3) samples++;
+}
+bool account_salt(uint8_t salt[16])
+{
+    if(crypto_random_salt(salt)) return true;
+    if(samples<3) return false;
+    account_key_timing();
+    for(unsigned i=0;i<16;i++) salt[i]=timing_state[i];
+    return true;
+}
diff --git a/kernel/security/crypto.h b/kernel/security/crypto.h
index c6f9389..437951d 100644
--- a/kernel/security/crypto.h
+++ b/kernel/security/crypto.h
@@ -10,6 +10,8 @@
 
 void crypto_wipe(void *data, unsigned size);
 
+void account_key_timing(void);
+bool account_salt(uint8_t salt[16]);
 bool crypto_random_salt(
     uint8_t salt[CRYPTO_SALT_SIZE]
 );
diff --git a/kernel/security/identity.c b/kernel/security/identity.c
index d9e91f3..da294f4 100644
--- a/kernel/security/identity.c
+++ b/kernel/security/identity.c
@@ -261,6 +261,26 @@ enum identity_result identity_add(bool g,const char *name,const char *primary)
     enum identity_result result=load();
     return result==ID_OK?finish(add(g,name,primary)):result;
 }
+/* Derive before allocating a UID or home. Publish the user, credential
+ * and unlocked state together, using the ordinary unprivileged users group. */
+enum identity_result identity_register(const char *name,const char *password)
+{
+    if(!valid_name(name) || !password || !*password) return ID_INVALID;
+    struct credential candidate={0};
+    enum identity_result rc=load();
+    if(rc!=ID_OK) return rc;
+    if(find(false,name)) rc=ID_EXISTS;
+    else if(!account_salt(candidate.salt)) rc=ID_ENTROPY;
+    else if(!crypto_derive(password,candidate.salt,candidate.hash)) rc=ID_INVALID;
+    else rc=add(false,name,"users");
+    if(rc==ID_OK){
+        secrets[nu-1]=candidate;
+        users[nu-1].has_password=true;
+        users[nu-1].locked=false;
+    }
+    crypto_wipe(&candidate,sizeof candidate);
+    return finish(rc);
+}
 static enum identity_result edit(bool g,const char *name,const char *op,const char *value)
 {
     struct identity_record *r=find(g,name);
@@ -328,7 +348,7 @@ enum identity_result identity_password(const char *name,const char *password)
     struct identity_record *r=find(false,name);
     if(!r || !r->id) return finish(ID_INVALID);
     struct credential *s=&secrets[r-users];
-    if(!crypto_random_salt(s->salt)) return finish(ID_ENTROPY);
+    if(!account_salt(s->salt)) return finish(ID_ENTROPY);
     if(!crypto_derive(password,s->salt,s->hash)) return finish(ID_INVALID);
     r->has_password=true;
     return finish(ID_OK);
diff --git a/kernel/security/identity.h b/kernel/security/identity.h
index 8e5ceef..5455abd 100644
--- a/kernel/security/identity.h
+++ b/kernel/security/identity.h
@@ -14,6 +14,7 @@ enum identity_result {
     ID_OK, ID_INVALID, ID_EXISTS, ID_FULL, ID_GROUP_MISSING,
     ID_DAMAGED, ID_IO, ID_BUSY, ID_HOME, ID_ENTROPY, ID_LOCKED, ID_UNKNOWN
 };
+enum identity_result identity_register(const char *,const char *);
 enum identity_result identity_load(void);
 unsigned identity_count(bool group);
 const struct identity_record *identity_at(bool group,unsigned i);
diff --git a/kernel/shell/shell.c b/kernel/shell/shell.c
index 87fd1b8..bf72474 100644
--- a/kernel/shell/shell.c
+++ b/kernel/shell/shell.c
@@ -73,6 +73,7 @@ static bool read_line(
 
     for (;;) {
         char c = read_key();
+        if(hidden && !expired) account_key_timing();
         if (expired) {
             crypto_wipe(buffer,capacity);
             return false;
@@ -167,12 +168,12 @@ static void status_ok(
 /* Create a normal user profile using the identity database. */
 static bool register_profile(
     struct vga_console *console,
-    char *result
+    char *result, char *pending
 )
 {
     char name[ACCOUNT_NAME_MAX + 1] = {0};
-    char password[128] = {0};
-    char confirmation[128] = {0};
+    char password[ACCOUNT_PASSWORD_MAX+1] = {0};
+    char confirmation[ACCOUNT_PASSWORD_MAX+1] = {0};
 
     bool success = false;
 
@@ -182,7 +183,7 @@ static bool register_profile(
 
     if (!read_line(console, name, sizeof(name), false) ||
         !account_valid_name(name)) {
-        print_line(console, "Invalid username.");
+        print_line(console, "Start with a lowercase letter. Use a-z, 0-9, _ or - (max 32).");
         goto done;
     }
 
@@ -195,7 +196,7 @@ static bool register_profile(
 
     if (!read_line(console, password, sizeof(password), true) ||
         !password[0]) {
-        print_line(console, "A password is required.");
+        print_line(console, "Use 1 to 64 printable characters.");
         goto done;
     }
 
@@ -224,32 +225,17 @@ static bool register_profile(
         goto done;
     }
 
-    enum identity_result status =
-        identity_add(false, name, "users");
-
-    if (status != ID_OK) {
-        print_line(console, "Could not create profile.");
+    print_line(console,"Saving profile. Please wait...");
+    enum identity_result status=identity_register(name,password);
+    if(status!=ID_OK){
+        print_line(console,status==ID_HOME?"Home exists or cannot be created. Try another name.":
+            status==ID_FULL?"Profile limit reached.":
+            status==ID_INVALID?"Reserved name or invalid password.":
+            status==ID_ENTROPY?"Insufficient input timing. Retry password entry.":
+            "Cannot save profile. Check NullFS space and permissions.");
         goto done;
     }
-
-    status = identity_password(name, password);
-
-    if (status != ID_OK) {
-        print_line(console,
-            "Profile created but password setup failed.");
-        print_line(console,
-            "The new profile remains locked.");
-        goto done;
-    }
-
-    status = identity_edit(false, name, "-U", "");
-
-    if (status != ID_OK) {
-        print_line(console,
-            "Profile created but could not be unlocked.");
-        goto done;
-    }
-
+    copy_string(pending,password);
     copy_string(result, name);
     print_line(console, "Profile registered successfully.");
     success = true;
@@ -262,12 +248,13 @@ done:
     return success;
 }
 
-static bool choose_profile(struct vga_console *console, char *name)
+static bool choose_profile(struct vga_console *console, char *name, char *pending)
 {
+    pending[0]=0;
     char choice[ACCOUNT_NAME_MAX + 1] = {0};
     if (identity_load() != ID_OK) {
-        print_line(console, "Profile database unavailable.");
-        return false;
+        print_line(console, "Profile database unavailable. Administrator login only.");
+        return account_root_name(name);
     }
     unsigned count = identity_count(false);
     if (!count) {
@@ -282,14 +269,16 @@ static bool choose_profile(struct vga_console *console, char *name)
         char digits[12]; unsigned v=i+1,k=0;
         do { digits[k++]=(char)('0'+v%10); v/=10; } while(v && k<10);
         while(k) vga_putc(console,digits[--k]);
-        vga_write(console,". "); print_line(console,u->name);
+        vga_write(console,". "); vga_write(console,u->name);
+        print_line(console,u->locked?" [locked]":"");
     }
+    print_line(console,"R. Register a new profile");
     vga_write(console,"Profile number or username: ");
     if (!read_line(console,choice,sizeof choice,false) || !*choice)
         return false;
-    if ((choice[0] == 'r' || choice[0] == 'R') &&
+    if ((choice[0] == 'R' || (choice[0] == 'r' && !identity_find(false,choice))) &&
         choice[1] == 0) {
-        return register_profile(console, name);
+        return register_profile(console, name, pending);
     }
 
 
@@ -357,7 +346,7 @@ static void unlocked_session(
 
             print_line(
                 console,
-                "A nonblank password is required."
+                "Choose a password (1-64 characters). Typing is hidden."
             );
 
             vga_write(console, "Root Password: ");
@@ -390,8 +379,10 @@ static void unlocked_session(
             enum account_result result =
                 ACCOUNT_BAD_PASSWORD;
 
-            if (match)
+            if (match) {
+                print_line(console,"Saving administrator account. Please wait...");
                 result = account_create_root(name, password);
+            }
 
             crypto_wipe(password, sizeof(password));
             crypto_wipe(confirm, sizeof(confirm));
@@ -425,14 +416,18 @@ static void unlocked_session(
             }
 
         } else {
-            if (!choose_profile(console, name)) {
+            if (!choose_profile(console, name, password)) {
                 print_line(console,
                     "Choose a valid profile to continue.");
                 continue;
             }
 
-            vga_write(console,"Password: ");
-            bool valid=read_line(console,password,sizeof password,true);
+            bool valid=true;
+            if(!*password){
+                vga_write(console,"Password: ");
+                valid=read_line(console,password,sizeof password,true);
+            }
+            print_line(console,"Checking credentials. Please wait...");
             struct shell_session candidate={0};
             bool ok=valid && login_check(&candidate,name,password);
             crypto_wipe(password,sizeof password);
@@ -532,7 +527,7 @@ static bool update_account(
     } else {
         print_line(
             console,
-            "A nonblank password is required."
+            "Choose a password (1-64 characters). Typing is hidden."
         );
 
         vga_write(console, "New Password: ");
diff --git a/tools/disk11.py b/tools/disk11.py
index b5de004..32740a4 100644
--- a/tools/disk11.py
+++ b/tools/disk11.py
@@ -31,8 +31,8 @@ def loader(w,disk_id):
 def header(cat):
     need(328<=len(cat)<=1288,'invalid catalog length')
     return (struct.pack('<8sII',b'NULAB011',len(cat),0)+cat).ljust(1536,b'\0')
-def build(out):
-    iso=out/'NullOS-11.0.iso'
+def build(out,payload=None):
+    iso=payload or out/'NullOS-11.0.iso'
     raw=out/'boot/nullos.img'
     need(iso.stat().st_size<=24*1024**2-1536,'ISO exceeds slot; do not distribute')
     image=iso.read_bytes()
diff --git a/tools/publish144.py b/tools/publish144.py
index e08e6ee..d19a1ff 100644
--- a/tools/publish144.py
+++ b/tools/publish144.py
@@ -22,11 +22,14 @@ def snapshot(root,serial):
         return npkg.pack2('gitrefs',serial,{'HEAD':git('rev-parse','HEAD'),
             'files':git('ls-files'),'log':git('log','-1','--format=%h %s')},{})
 
-def publish(serial,iso,packages):
+def publish(serial,iso,packages,envelope=False):
     need(0<serial<2**32 and repo.KEY.is_file(),'missing serial or signing key')
     need(32774<=iso.stat().st_size<=24*1024*1024-4096,'bad ISO size')
     raw=iso.read_bytes()
-    need(raw[32769:32774]==b'CD001','expected ISO9660')
+    if envelope:
+        need(raw[:8]==b'NULKIMG1' and not len(raw)%512,'invalid kernel envelope')
+    else:
+        need(raw[32769:32774]==b'CD001','expected ISO9660')
     out=iso.parent/'https'
     out.mkdir()
     rows={};deps={};versions={}
'''.encode()

TLS=r'''diff --git a/kernel/drivers/https12.c b/kernel/drivers/https12.c
index 427ccfb..6d5fbf4 100644
--- a/kernel/drivers/https12.c
+++ b/kernel/drivers/https12.c
@@ -112,6 +112,34 @@ static const char *body(uint8_t *p,unsigned n,bool exact){
     return 0;
 }
 static char *add(char *p,const char *s){while(*s)*p++=*s++;return p;}
+/* Optional host OS entropy for VMs without a hardware RNG. Kept separate
+ * from the connection object, which is wiped between HTTPS requests. */
+static br_hmac_drbg_context host_rng DATA12={0};
+static bool host_ready DATA12=false;
+int https_seed22(const char *hex)
+{
+    uint8_t raw[32]={0};
+    int ok=0;
+    if(!hex || strlen(hex)!=64) return 0;
+    unsigned varied=0;
+    for(unsigned i=0;i<64;i++){
+        unsigned ch=(unsigned char)hex[i];
+        if(ch>='A' && ch<='F') ch+='a'-'A';
+        if(ch>='0' && ch<='9') ch-='0';
+        else if(ch>='a' && ch<='f') ch=ch-'a'+10;
+        else goto done;
+        raw[i/2]=(raw[i/2]<<4)|ch;
+    }
+    for(unsigned i=1;i<32;i++) varied|=raw[i]^raw[0];
+    if(!varied) goto done;
+    if(host_ready) br_hmac_drbg_update(&host_rng,raw,sizeof raw);
+    else br_hmac_drbg_init(&host_rng,&br_sha256_vtable,raw,sizeof raw);
+    host_ready=true;
+    ok=1;
+done:
+    crypto_wipe(raw,sizeof raw);
+    return ok;
+}
 static const char *begin12(const char *leaf,unsigned cap){
     https12_close();error12=0;
     uint32_t days,sec;
@@ -121,7 +149,9 @@ static const char *begin12(const char *leaf,unsigned cap){
         if(!((*p>='a' && *p<='z')||(*p>='A'&&*p<='Z')||(*p>='0'&&*p<='9')||*p=='.'||*p=='-'||*p=='_'))return "Bad release path.";
     if(!rtc_tls12(&days,&sec))return "Invalid RTC date. Set VM clock to UTC.";
     if(!crypto_random_salt(seed) || !crypto_random_salt(seed+16)){
-        crypto_wipe(seed,sizeof seed);return "No RDRAND entropy. HTTPS disabled.";
+        crypto_wipe(seed,sizeof seed);
+        if(!host_ready) return "No RDRAND. Run ast net seed as root before HTTPS.";
+        br_hmac_drbg_generate(&host_rng,seed,sizeof seed);
     }
     static const uint16_t suites[]={
         BR_TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305_SHA256,
diff --git a/kernel/drivers/https12.h b/kernel/drivers/https12.h
index 2b36411..13ea0c1 100644
--- a/kernel/drivers/https12.h
+++ b/kernel/drivers/https12.h
@@ -7,3 +7,5 @@ const char *https12_part(uint8_t *,unsigned);
 void https12_close(void);
 unsigned speed12(void);
 unsigned tls_error12(void);
+
+int https_seed22(const char *hex);
diff --git a/kernel/shell/commands.c b/kernel/shell/commands.c
index 34b8f42..8f6060d 100644
--- a/kernel/shell/commands.c
+++ b/kernel/shell/commands.c
@@ -1572,6 +1572,19 @@ bool commands_execute(
     }
 #endif
     if(ip_cmd(console,line,argument)) return true;
+#ifndef NULLOS_77_TEST
+    if(equal(line,"ast") && equal(argument,"net seed")){
+        if(session->uid || !input){print_line(console,"Administrator required.");return true;}
+        char secret[65]={0};
+        print_line(console,"Generate a fresh 64-digit hex value on your host for each boot.");
+        print_line(console,"Never reuse it after a VM restore. Keep it private.");
+        vga_write(console,"Host randomness (hidden): ");
+        bool ok=input(console,secret,sizeof secret,true) && https_seed22(secret);
+        crypto_wipe(secret,sizeof secret);
+        print_line(console,ok?"TLS generator seeded. Try ast net check.":"Invalid seed. Enter 64 random hex digits.");
+        return true;
+    }
+#endif
     if (equal(line,"ast")) {
         ast_run(console,session,cfg,argument,cwd);
 #ifndef NULLOS_77_TEST
diff --git a/tools/loop12.c b/tools/loop12.c
index 2777432..f18bc4d 100644
--- a/tools/loop12.c
+++ b/tools/loop12.c
@@ -25,13 +25,21 @@ bool rtc_tls12(uint32_t *days,uint32_t *secs){
     time_t t=time(0);*days=t/86400+719528+dayoff;*secs=t%86400;return true;
 }
 uint64_t timer_ticks(void){return (uint64_t)time(0)*100;}
-bool crypto_random_salt(uint8_t p[16]){return getentropy(p,16)==0;}
+static bool no_rng;
+bool crypto_random_salt(uint8_t p[16]){return !no_rng && getentropy(p,16)==0;}
 #ifndef DIRECT12
 void crypto_wipe(void *p,unsigned n){volatile uint8_t *b=p;while(n--)*b++=0;}
 int main(int argc,char **argv){
     assert(argc==3);
     port=atoi(argv[1]);dayoff=atoi(argv[2]);if(dayoff==-1)dayoff=0;
     uint8_t data[131075];unsigned n;
+    no_rng=true;
+    assert(!https_seed22("bad"));
+    char hex[65];uint8_t host[32];
+    assert(getentropy(host,sizeof host)==0);
+    for(int i=0;i<32;i++) sprintf(hex+2*i,"%02x",host[i]);
+    assert(https12_get("index.bin",data,32,&n) && !n);
+    assert(https_seed22(hex));
     const char *e=https12_get("index.bin",data,32,&n);
     if(atoi(argv[2])){
         assert(e && tls_error12()!=0);printf("PASS: certificate rejected (%u)\n",tls_error12());return 0;
'''.encode()

AUTO=r'''diff --git a/kernel/drivers/ata.c b/kernel/drivers/ata.c
index a15811e..5413caf 100644
--- a/kernel/drivers/ata.c
+++ b/kernel/drivers/ata.c
@@ -840,3 +840,44 @@ static bool burst12(uint32_t lba,uint8_t *buf,unsigned count,bool write)
 }
 #define REAL_ATA12 1
 #include "slots11.inc"
+
+/* Sector 34 is reserved only on explicitly personalized A/B disks.
+ * Consume the old seed only after committing and verifying its successor.
+ * No interface accepts a caller-selected sector or replacement bytes. */
+int ata_boot_seed23(char hex[65])
+{
+    enum { SECTOR=34 };
+    static const char digits[]="0123456789abcdef";
+    uint8_t disk[512]={0},verify[512]={0},digest[32]={0},session[32]={0};
+    int result=0;
+    if(!ata_read_sector(33,verify) ||
+       !crypto_equal(verify,(const uint8_t *)"NULVDI11",8) ||
+       !ata_read_sector(SECTOR,disk) ||
+       !crypto_equal(disk,(const uint8_t *)"NULRNG23",8)) goto done;
+    result=-1;
+    if(!crypto_equal(disk+8,verify+8,8)) goto done;
+    for(unsigned i=80;i<512;i++) if(disk[i]) goto done;
+    sha713(disk,48,digest);
+    if(!crypto_equal(digest,disk+48,32)) goto done;
+    /* Distinct domains for the in-memory generator and the next boot. */
+    disk[48]=1;
+    sha713(disk,49,session);
+    disk[48]=2;
+    sha713(disk,49,digest);
+    for(unsigned i=0;i<32;i++) disk[16+i]=digest[i];
+    sha713(disk,48,disk+48);
+    if(!write_internal11(SECTOR,disk,true) ||
+       !ata_read_sector(SECTOR,verify) || !crypto_equal(disk,verify,512)) goto done;
+    for(unsigned i=0;i<32;i++){
+        hex[2*i]=digits[session[i]>>4];
+        hex[2*i+1]=digits[session[i]&15];
+    }
+    hex[64]=0;
+    result=1;
+done:
+    crypto_wipe(disk,sizeof disk);
+    crypto_wipe(verify,sizeof verify);
+    crypto_wipe(session,sizeof session);
+    crypto_wipe(digest,sizeof digest);
+    return result;
+}
diff --git a/kernel/drivers/ata.h b/kernel/drivers/ata.h
index 92d05f8..d71db8a 100644
--- a/kernel/drivers/ata.h
+++ b/kernel/drivers/ata.h
@@ -11,6 +11,7 @@
 /* Driver initialization */
 
 bool ata_init(void);
+int ata_boot_seed23(char hex[65]);
 
 /* Device information */
 
diff --git a/kernel/shell/shell.c b/kernel/shell/shell.c
--- a/kernel/shell/shell.c
+++ b/kernel/shell/shell.c
@@ -1,4 +1,6 @@
 #include "shell.h"
+#include "../drivers/ata.h"
+#include "../drivers/https12.h"
 #include "commands.h"
 #include "../security/identity.h"
 #include "memory.h"
@@ -634,6 +636,13 @@
 
     if (heap_self_test()) {
         status_ok(console, "Kernel heap initialized.");
+        char boot_seed[65]={0};
+        int seeded=ata_boot_seed23(boot_seed);
+        if(seeded==1 && https_seed22(boot_seed))
+            status_ok(console,"HTTPS seeded automatically for this boot.");
+        else if(seeded)
+            print_line(console,"Disk seed unavailable. Check disk writes or re-personalize.");
+        crypto_wipe(boot_seed,sizeof boot_seed);
         net_start();
 
         net_poll();
'''.encode()
HASH='ade3615996fb1328b9b042575b3370c32e8b9a9ff07c02b688dc2b551d68dac8'

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,sp.CalledProcessError) as e:sys.exit('Failed: '+str(e))

#!/usr/bin/env python3
"""NullOS compatibility update 20 | release 14.4 | Linux / Codespaces.
Run from repo root. Default stages, tests and installs. --build N also
builds locally. No checkout, Git staging, commit, push or VM changes.
--show prints the plain patch. --undo removes the unmodified patch.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

def patch(root, reverse=False, check=False):
    args = ['git', 'apply', '--whitespace=nowarn']
    if reverse:
        args.append('--reverse')
    if check:
        args.append('--check')
    return subprocess.run(args+['-'], input=DIFF, cwd=root,
                          stderr=subprocess.PIPE)

def need(test, message):
    if not test:
        raise ValueError(message)

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    g=cli.add_mutually_exclusive_group()
    g.add_argument('--check',action='store_true')
    g.add_argument('--show',action='store_true')
    g.add_argument('--undo',action='store_true')
    g.add_argument('--build',type=int,metavar='SERIAL')
    args=cli.parse_args()
    need(hashlib.sha256(DIFF).hexdigest()=='5e59be038e3f65bca0fe270feac4f17bb3b08005ae4942081ea79202c20294c3','Damaged installer')
    if args.show:
        sys.stdout.buffer.write(DIFF)
        return
    root=Path.cwd()
    need((root/'tools/build-144.sh').is_file(),'Run at the release 14.4 repo root.')
    installed=patch(root,reverse=True,check=True).returncode==0
    if args.undo:
        need(installed,'Cannot reverse patch cleanly. Inspect local edits.')
        result=patch(root,reverse=True)
        need(result.returncode==0,result.stderr.decode())
        print('[ OK ] Reversed source patch. Builds and feed retained.')
        return
    if not installed:
        check=patch(root,check=True)
        need(check.returncode==0,'Cannot patch this checkout. '+check.stderr.decode())
    if args.build is not None:
        serial=args.build
        header=(root/'updates/index').read_bytes()[:16]
        need(len(header)==16 and header[:4]==b'N141' and header[8:12]==b'NUL7','Unknown update index format.')
        current=int.from_bytes(header[12:16],'big')
        need(max(20,current+1)<=serial<=4294967295,f'Use an unused serial above {current}, minimum 20.')
        need(not any((root/'updates').glob(f'Null-*-{serial}.bundle')), 'Bundles already exist for this serial.')
        need(os.environ.get('NULLOS_FAT_ONLY')=='1' or shutil.which('mkntfs',path='/usr/sbin:/sbin:'+os.environ.get('PATH','')),
             'Install ntfs-3g on the Linux build host first.')
        need(not any(p.is_dir() for p in root.glob(f'build-*-{serial}')),'Build serial already used locally.')
        need((Path.home()/'.config/nullos/release713.pem').is_file(),'Local signing key unavailable.')
    with tempfile.TemporaryDirectory(prefix='nullos-20-') as stage:
        for d in ('boot','kernel','tools','userspace','packages'):
            if d=='packages' and not Path(d).exists():continue
            if d=='packages':
                need(not Path(d).is_symlink() and not any(f.is_symlink() for f in Path(d).iterdir()),
                     'Use ordinary files and directories in packages/.')
            shutil.copytree(d,Path(stage)/d,symlinks=(d=='packages'),ignore=shutil.ignore_patterns(
                '__pycache__','*.img','*.iso','*.pem','*.bundle','*.vdi'))
        if not installed:
            result=patch(stage)
            need(result.returncode==0,result.stderr.decode())
        for test in ['test-813.py','test-9.py','test-143.py','test-144.py']:
            print('[ TEST ]',test,flush=True)
            subprocess.run([sys.executable,'-B','tools/'+test],check=True,cwd=stage,
                           env=dict(os.environ,PYTHONOPTIMIZE='0',PYTHONDONTWRITEBYTECODE='1'))
    if args.check:
        print('[ OK ] Tests passed. Source tree unchanged.')
        return
    if not installed:
        result=patch(root)
        need(result.returncode==0,result.stderr.decode())
    print('[ OK ] Compatibility update 20 installed. Undo with --undo.',flush=True)
    if args.build is not None:
        subprocess.run(['bash','tools/build-144.sh',str(args.build)],check=True)
    else:
        print('Next: python3 nullos-20.py --build NEW_SERIAL')

DIFF=r'''diff --git a/kernel/process/compat813.inc b/kernel/process/compat813.inc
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

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,subprocess.CalledProcessError) as error:
        sys.exit('[ FAILED ] '+str(error))

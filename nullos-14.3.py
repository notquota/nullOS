#!/usr/bin/env python3
"""NullOS 14.3 | release 14.2 | Linux / Codespaces.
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
    need(hashlib.sha256(DIFF).hexdigest()=='a9e27190031a1827103bcdb1332e4403d638a88839091a390001396175aa05f7','Damaged installer')
    if args.show:
        sys.stdout.buffer.write(DIFF)
        return
    root=Path.cwd()
    need((root/'tools/build-142.sh').is_file(),'Run at the release 14.2 repo root.')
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
        need(os.environ.get('NULLOS_FAT_ONLY')=='1' or shutil.which('mkntfs',path='/usr/sbin:/sbin:'+os.environ.get('PATH','')),
             'Install ntfs-3g on the Linux build host first.')
        need(17<=serial<=4294967295,'Use an unused integer release serial >=17.')
        need(not any(p.is_dir() for p in root.glob(f'build-*-{serial}')),'Build serial already used locally.')
        need((Path.home()/'.config/nullos/release713.pem').is_file(),'Local signing key unavailable.')
        for name in ['firmware-6.bin','board-2.bin']:
            need((root/'firmware/ath10k/QCA9377/hw1.0'/name).is_file(),'Missing local Wi-Fi firmware '+name)
    with tempfile.TemporaryDirectory(prefix='nullos-143-') as stage:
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
        for test in ['test-143.py','test-142.py','test-11.py','test-12.py']:
            print('[ TEST ]',test,flush=True)
            subprocess.run([sys.executable,'-B','tools/'+test],check=True,cwd=stage,
                           env=dict(os.environ,PYTHONOPTIMIZE='0',PYTHONDONTWRITEBYTECODE='1'))
    if args.check:
        print('[ OK ] Tests passed. Source tree unchanged.')
        return
    if not installed:
        result=patch(root)
        need(result.returncode==0,result.stderr.decode())
    print('[ OK ] 14.3 sources installed. Undo with --undo.',flush=True)
    if args.build is not None:
        subprocess.run(['bash','tools/build-143.sh',str(args.build)],check=True)
    else:
        print('Next: bash tools/build-143.sh NEW_SERIAL')

DIFF=r'''diff --git a/kernel/fs/rootfs.c b/kernel/fs/rootfs.c
index 5ee4bd3eb8463ad1bdc4c7e7cec3d57bd688a0e3..8de63b4854e6c3a28ca30010eed7d44745163378 100644
--- a/kernel/fs/rootfs.c
+++ b/kernel/fs/rootfs.c
@@ -33,6 +33,7 @@ bool rootfs_init(void)
         "/var/tmp",
         "/kernel",
         "/kernel/updates",
+        "/packages",
         "/apps"
     };
 
diff --git a/kernel/shell/ast.inc b/kernel/shell/ast.inc
index 031437d19f9aa7ce84abb7a3bc101d12bc451418..0662b9565ba7f02303d70144d2c274b815ed7ff5 100644
--- a/kernel/shell/ast.inc
+++ b/kernel/shell/ast.inc
@@ -237,9 +237,9 @@ static void ast_run(struct vga_console *c,const struct shell_session *s,
     if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
     if(*rest) {ast_reference(c,arg);return;}
     if(equal(arg,"version") || equal(arg,"--version")) {
-        print_line(c,"AST 3.0  |  NullOS 14.2  |  net 12  |  x86_64");
+        print_line(c,"AST 3.0  |  NullOS 14.3  |  net 12  |  x86_64");
 #if defined(NULLOS_BUILD_SERIAL) && NULLOS_BUILD_SERIAL
-        metric(c,"Kernel build: 14.2  |  release serial: ",NULLOS_BUILD_SERIAL);
+        metric(c,"Kernel build: 14.3  |  release serial: ",NULLOS_BUILD_SERIAL);
 #endif
     } else if(equal(arg,"info")) {
         ast_heading(c,"NullOS x86_64");
diff --git a/kernel/shell/commands.c b/kernel/shell/commands.c
index 5c07f4bd369a15732167ea1c9fe89d7b61aed50c..9a186a343906adcc30bf343b5163b8d2361455a6 100644
--- a/kernel/shell/commands.c
+++ b/kernel/shell/commands.c
@@ -217,7 +217,8 @@ static bool private_file(const char *path)
 
 static bool protected_file(const char *path)
 {
-    return private_file(path) ||
+    return private_file(path) || equal(path,"/packages") ||
+           (length(path)>=10 && crypto_equal((const uint8_t*)path,(const uint8_t*)"/packages/",10)) ||
            equal(path, "/etc/os-release");
 }
 
@@ -250,6 +251,7 @@ static bool reserved_dir(const char *path)
         "/usr/share",
         "/var/cache",
         "/var/tmp",
+        "/packages",
         "/apps"
     };
 
@@ -1090,7 +1092,7 @@ static bool tools(
 
             print_line(
                 c,
-                "Package installation and execution not implemented."
+                "Use pkg sync, then pkg run NAME.npkg [--entry MEMBER] [ARGS]."
             );
 
         } else {
@@ -1491,6 +1493,8 @@ usage:
 #include "ast.inc"
 #include "editor8.inc"
 #include "native89.inc"
+#include "packages143.inc"
+#include "formats143.inc"
 #include "host9.inc"
 
 bool commands_execute(
@@ -1517,6 +1521,22 @@ bool commands_execute(
     char *argument = split(line);
     if (equal(line,"logout") && !*argument) return false;
     if (session->must_change) {print_line(console,"Change administrator password first.");return true;}
+    if(equal(line,"format")){
+        if(session->uid)print_line(console,"Administrator required.");
+        else format143(console,cwd,argument);
+        return true;
+    }
+    if(ext143(line) || (equal(line,"pkg") && (equal(argument,"sync") || equal(argument,"run") ||
+       (length(argument)>3 && space(argument[3]) && argument[0]=='r' && argument[1]=='u' && argument[2]=='n')))){
+        if(session->uid)print_line(console,"Administrator required.");
+        else if(!equal(line,"pkg"))package143(console,cwd,line,argument);
+        else if(equal(argument,"sync"))print_line(console,sync143(console)?"Verified /packages.":"Check ast verify pkgstore and disk space.");
+        else{
+            char *file=split(argument),*args=split(file);
+            package143(console,cwd,file,args);
+        }
+        return true;
+    }
     if(equal(line,"exec") || equal(line,"elfinfo") || equal(line,"lx") || equal(line,"lxinfo")){
         command89(console,cwd,session->uid,equal(line,"elfinfo") || equal(line,"lxinfo"),
                   equal(line,"lx") || equal(line,"lxinfo"),argument);
diff --git a/kernel/shell/commands.h b/kernel/shell/commands.h
index a657763547c5c39fb02bceafbe251fa842f3a652..7a77902c4dd435f3f9138a3a183ddefa89fa25d9 100644
--- a/kernel/shell/commands.h
+++ b/kernel/shell/commands.h
@@ -35,6 +35,7 @@ bool login_check(struct shell_session *, const char *, const char *);
 bool auth_event(const char *,unsigned,unsigned);
 bool switch_session(struct vga_console *,struct shell_session *,char *,const char *,shell_input_fn);
 
+void packages143_login(struct vga_console *);
 void ast_login10(struct vga_console *);
 bool commands_execute(
     struct vga_console *console,
diff --git a/kernel/shell/formats143.inc b/kernel/shell/formats143.inc
new file mode 100644
index 0000000000000000000000000000000000000000..04e4466df5ee72e4d97c90cae448b9d5e71ea400
--- /dev/null
+++ b/kernel/shell/formats143.inc
@@ -0,0 +1,76 @@
+/* Signed, indexed templates. NullFS builds the file backwards, then we
+ * verify the result forwards. Every offset is relative to a regular file. */
+enum { IMAGE143=64u*1024*1024, BLOCK143=4092, COUNT143=(IMAGE143+4091)/4092,
+       DATA143=12+4*(COUNT143+1) };
+typedef struct {
+    const uint8_t *index,*payload;
+    unsigned size,position,volume;
+    bool fat,ok;
+} Template143;
+static bool template143(Template143 *t,const uint8_t *data,unsigned n,bool fat,unsigned id){
+    if(n<DATA143 || be713(data)!=(fat?0x46313433u:0x4e313433u) ||
+       be713(data+4)!=IMAGE143 || be713(data+8)!=COUNT143 || be713(data+12) ||
+       be713(data+DATA143-4)!=n-DATA143)return false;
+    *t=(Template143){data+12,data+DATA143,n-DATA143,0,id,fat,true};
+    return true;
+}
+static bool imageBlock143(void *ctx,uint32_t offset,uint8_t *dst,uint32_t n){
+    Template143 *t=ctx;
+    if(offset>=IMAGE143 || offset%BLOCK143 || n>BLOCK143 ||
+       n!=(IMAGE143-offset<BLOCK143?IMAGE143-offset:BLOCK143))return false;
+    const uint8_t *slot=t->index+4*(offset/BLOCK143);
+    unsigned start=be713(slot),end=be713(slot+4);
+    if(end<start || end>t->size || end-start>n+1)return false;
+    if(start!=end && !unpack85(t->payload+start,end-start,n))return false;
+    for(unsigned i=0;i<n;i++)dst[i]=start==end?0:tx85.buf[i];
+    /* Change just the serial field in both copies of the boot sector. */
+    unsigned primary=t->fat?67:72;
+    unsigned backup=primary+(t->fat?6*512:IMAGE143-512);
+    for(unsigned i=0;i<4;i++){
+        if(primary+i>=offset && primary+i-offset<n)dst[primary+i-offset]=(uint8_t)(t->volume>>(8*i));
+        if(backup+i>=offset && backup+i-offset<n)dst[backup+i-offset]=(uint8_t)(t->volume>>(8*i));
+    }
+    return true;
+}
+static void compare143(const void *data,uint32_t n,void *ctx){
+    Template143 *t=ctx;
+    uint8_t block[BLOCK143];
+    if(!t->ok || !imageBlock143(t,t->position,block,n) || !crypto_equal(data,block,n)){t->ok=false;return;}
+    t->position+=n;
+}
+static bool createImage143(const char *path,Template143 *t){
+    uint32_t free;
+    if(!leaf9(path) || !suffix143(path,".img") || exists85(path) ||
+       !nullfs_free_count(&free) || free<COUNT143 ||
+       !nullfs_create_entry(path,NULLFS_FILE,0))return false;
+    if(nf_fill_empty(path,IMAGE143,imageBlock143,t) && nullfs_stream_file(path,compare143,t) &&
+       t->ok && t->position==IMAGE143)return true;
+    (void)nullfs_unlink(path);
+    return false;
+}
+static void format143(struct vga_console *c,char *cwd,char *args){
+    char *name=split(args),path[SHELL_PATH_CAPACITY];
+    bool fat=equal(args,"fat32");
+    if((!fat && !equal(args,"ntfs")) || !*name || !resolve_path(cwd,name,path) ||
+       !leaf9(path) || !suffix143(path,".img")){
+        print_line(c,"format fat32|ntfs /root/NAME.img (new 64 MiB image only)");return;
+    }
+    if(exists85(path)){print_line(c,"File already exists. Nothing changed.");return;}
+    Info85 v;
+    tx85.c=c;
+    const char *source=fat?"/apps/formats/fat32.seed":"/apps/formats/ntfs.seed";
+    if(!local85("formats",&v,true) || !exists85(source)){
+        print_line(c,"Missing verified template. Check ast verify formats and build options.");return;
+    }
+    unsigned id=2166136261u,n;
+    for(unsigned i=0;path[i];i++)id=(id^(uint8_t)path[i])*16777619u;
+    uint8_t *seed=read89(source,1048576,&n);
+    Template143 t;
+    bool ok=seed && template143(&t,seed,n,fat,id);
+    if(ok){
+        print_line(c,"Writing and verifying 64 MiB. Wait for completion.");
+        ok=createImage143(path,&t);
+    }
+    if(seed)kvfree(seed);
+    print_line(c,ok?"Image created and verified.":"Image failed. Check space, file and template.");
+}
diff --git a/kernel/shell/help.c b/kernel/shell/help.c
index 20ec3e4a2bab96425b64fa15607ff0ce764ebbf6..28aee5652871f3acba944796eef6d3051c5ccb05 100644
--- a/kernel/shell/help.c
+++ b/kernel/shell/help.c
@@ -17,6 +17,9 @@ static const struct help_entry entries[] = {
     {"AST","ast","ast boot [status|stage]","Inspect VDI slots or retry the kernel update."},
     {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
     {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
+    {"Packages","pkg","pkg sync | pkg run FILE [--entry NAME] [ARGS]","Refresh or launch a signed /packages file."},
+    {"Packages","pkg","FILE.npkg | FILE.deb | FILE.tar.gz | FILE.tar.xz | FILE.pkg.tar","Run a prepared package by name."},
+    {"Files","format","format fat32|ntfs /root/NAME.img","Create a new 64 MiB image. No overwrite."},
     {"Processes","python","python [-1|-2] FILE.py","Run NPy scripts. Default Python 2 syntax subset."},
     {"Processes","program","NAME [ARGS]","Run /bin or a unique signed package executable as root."},
     {"Processes","lx","lx APP --out /root/NEW","Save a new file after successful exit."},
diff --git a/kernel/shell/native89.inc b/kernel/shell/native89.inc
index 92b4d2d7ac41f1d78813cc42ecfa54c32b8524b7..e82359f1f29d0c82e89f46494dc9b731695b41e3 100644
--- a/kernel/shell/native89.inc
+++ b/kernel/shell/native89.inc
@@ -55,7 +55,7 @@ static bool wait89(struct vga_console *c,uint64_t id,bool tty)
     }
     print_line(c,"exec: task no longer present.");return false;
 }
-static void execute142(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args,bool detect)
+static void exec143(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args,bool detect,const void *packed,unsigned packedSize)
 {
     if(uid){print_line(c,"Administrator required for native applications.");return;}
     unsigned len=length(args);
@@ -69,7 +69,8 @@ static void execute142(struct vga_console *c,char *cwd,unsigned uid,bool probe,b
     void *image=0,*input=0;
     const void *data=_binary_nread_start;
     unsigned n=(unsigned)((uintptr_t)_binary_nread_end-(uintptr_t)_binary_nread_start);
-    if(compat || !equal(args,"nread")){
+    if(packed){data=packed;n=packedSize;}
+    else if(compat || !equal(args,"nread")){
         if(!resolve_path(cwd,args,path) || (compat && !ancestor("/apps",path)) || !appFile89(c,path) ||
            !(image=read89(path,512*1024,&n))){
             print_line(c,compat?"lx: use a verified /apps/PACKAGE/APP (max 512 KiB).":"Use nread, /bin/APP or a verified /apps/PACKAGE/APP (max 512 KiB).");return;
@@ -77,7 +78,7 @@ static void execute142(struct vga_console *c,char *cwd,unsigned uid,bool probe,b
         data=image;
     }
     struct info89 info;
-    if(detect && image && ancestor("/apps",path))
+    if(detect && (packed || (image && ancestor("/apps",path))))
         compat=linux813(data,n,0,0,&info);
     if(!(compat?linux813:native89)(data,n,0,0,&info)){
         print_line(c,compat?"NullCompat: expected relocation-free Linux x86-64 PIE.":"Unsupported NullOS ELF or unresolved import.");goto done;
@@ -128,6 +129,9 @@ done:
     if(input) kvfree(input);
 }
 
+static void execute142(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args,bool detect){
+    exec143(c,cwd,uid,probe,compat,args,detect,0,0);
+}
 static void command89(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args){
     execute142(c,cwd,uid,probe,compat,args,false);
 }
diff --git a/kernel/shell/packages143.inc b/kernel/shell/packages143.inc
new file mode 100644
index 0000000000000000000000000000000000000000..23c24b6600c148075c37cd14ef6856082a014380
--- /dev/null
+++ b/kernel/shell/packages143.inc
@@ -0,0 +1,135 @@
+/* The outer signed pkgstore binds the archive, its compiled companion
+ * and all NPKG bytes. The inner NPKG2 hashes cover decompressed groups. */
+static bool suffix143(const char *s,const char *tail){
+    unsigned a=length(s),b=length(tail);
+    return a>b && equal(s+a-b,tail);
+}
+static bool ext143(const char *s){
+    return suffix143(s,".npkg") || suffix143(s,".deb") || suffix143(s,".tar") ||
+        suffix143(s,".tar.gz") || suffix143(s,".tar.xz") || suffix143(s,".tar.zst") ||
+        suffix143(s,".tar.bz2");
+}
+static bool store143(struct vga_console *c,Info85 *v){
+    tx85.c=c;
+    return exists85("/apps/pkgstore/.npkg") && local85("pkgstore",v,true) && is285(bytes713,8);
+}
+static bool sync143(struct vga_console *c){
+    Info85 v;
+    if(!store143(c,&v))return false;
+    /* On first use, leave any pre-existing unrelated files intact. */
+    const char *marker="/packages/.managed";
+    const char *label="NullOS pkgstore v1";
+    if(!nsame(marker,label,length(label))){
+        if(exists85(marker))return false;
+        for(unsigned i=0;i<v.nf;i++){
+            char dest[80];path85(dest,"/packages",v.files[i].name);
+            if(exists85(dest) && !file85(dest,&v.files[i],bytes713))return false;
+        }
+        if(!ncreate(marker,label,length(label)))return false;
+    }
+    for(unsigned i=0;i<v.nf;i++){
+        const File85 *f=&v.files[i];
+        char dest[80],src[80];
+        path85(dest,"/packages",f->name);
+        path85(src,"/apps/pkgstore",f->name);
+        if(file85(dest,f,bytes713))continue;
+        if(!f->size || f->size>1048576)return false;
+        unsigned n;
+        void *data=read89(src,1048576,&n);
+        if(!data)return false;
+        bool ok=n==f->size && (exists85(dest)?nullfs_write_file(dest,data,n):ncreate(dest,data,n));
+        kvfree(data);
+        if(!ok || !file85(dest,f,bytes713))return false;
+    }
+    return true;
+}
+void packages143_login(struct vga_console *c){
+    if(exists85("/apps/pkgstore") && !sync143(c))
+        print_line(c,"Package cache incomplete. Check space and run pkg sync.");
+}
+static bool bound143(const Info85 *v,const char *name,char *path){
+    for(unsigned i=0;i<v->nf;i++)if(equal(name,v->files[i].name)){
+        path85(path,"/packages",name);
+        return file85(path,&v->files[i],bytes713);
+    }
+    return false;
+}
+static bool extract143(const uint8_t *raw,unsigned size,const char *wanted,
+                       uint8_t *image,unsigned *imageSize,char *entry){
+    if(size<44 || !is285(raw,size) || raw[31] || !nname((const char*)raw+8) ||
+       !be713(raw+32))return false;
+    unsigned nf=be713(raw+36),nd=be713(raw+40);
+    if(!nf || nf>16 || nd>8 || size<44+28*nd)return false;
+    unsigned pos=44,total=0;
+    for(unsigned i=0;i<nd;i++,pos+=28){
+        Info85 dep;
+        if(raw[pos+23] || !nname((const char*)raw+pos) ||
+           !local85((const char*)raw+pos,&dep,true) || dep.version<be713(raw+pos+24))return false;
+    }
+    unsigned offsets[16];
+    for(unsigned i=0;i<nf;i++){
+        if(size-pos<52 || !nleaf(raw+pos))return false;
+        offsets[i]=pos;
+        unsigned n=be713(raw+pos+48);
+        if(n>LIMIT85-total)return false;
+        total+=n;pos+=52;
+        unsigned groups=(n+GROUP85-1)/GROUP85;
+        if(groups>(size-pos)/32)return false;
+        pos+=32*groups;
+    }
+    if(pos>DOC85)return false;
+    *imageSize=0;
+    for(unsigned i=0;i<nf;i++){
+        unsigned at=offsets[i],n=be713(raw+at+48);
+        const char *leaf=(const char*)raw+at;
+        bool select=!*imageSize && (!*wanted || equal(leaf,wanted)) && n>=64 && n<=524288;
+        for(unsigned j=0;j<n;j+=GROUP85){
+            if(size-pos<2)return false;
+            unsigned enc=raw[pos]*256u+raw[pos+1];pos+=2;
+            unsigned part=n-j<GROUP85?n-j:GROUP85;
+            if(!enc || enc>size-pos || enc>GROUP85+1 || !unpack85(raw+pos,enc,part) ||
+               !hash85(tx85.buf,part,raw+at+52+32*(j/GROUP85)))return false;
+            if(!j && (part<4 || be713(tx85.buf)!=0x7f454c46))select=false;
+            if(select)for(unsigned k=0;k<part;k++)image[j+k]=tx85.buf[k];
+            pos+=enc;
+        }
+        if(select){*imageSize=n;copy_string(entry,leaf);}
+    }
+    return pos==size && *imageSize;
+}
+static void package143(struct vga_console *c,char *cwd,const char *arg,char *args){
+    char path[SHELL_PATH_CAPACITY],leaf[56],entry[48],line[SHELL_LINE_CAPACITY+56];
+    const char *name=arg,*wanted="";
+    if(*arg=='/' || *arg=='.'){
+        if(!resolve_path(cwd,arg,path) || !ancestor("/packages",path) || length(path)<=10)goto bad;
+        name=path+10;
+    }
+    if(!ext143(name) || length(name)>47)goto bad;
+    copy_string(leaf,name);
+    Info85 store;
+    if(!store143(c,&store) || !bound143(&store,leaf,path))goto bad;
+    if(!suffix143(leaf,".npkg")){
+        if(length(leaf)>42)goto bad;
+        append85(leaf,".npkg");
+        if(!bound143(&store,leaf,path))goto bad;
+    }
+    if(length(args)>=7 && crypto_equal((const uint8_t*)args,(const uint8_t*)"--entry",7)
+       && (!args[7] || space(args[7]))){
+        args=split(args);wanted=args;args=split(args);
+        if(!*wanted){print_line(c,"Expected --entry MEMBER");return;}
+    }
+    unsigned size,n;
+    uint8_t *raw=read89(path,1048576,&size);
+    if(!raw)goto bad;
+    uint8_t *image=kvmalloc(524288);
+    bool ok=image && extract143(raw,size,wanted,image,&n,entry);
+    kvfree(raw);
+    if(ok && length(entry)+length(args)+2<=sizeof line){
+        copy_string(line,entry);append85(line," ");append85(line,args);
+        exec143(c,cwd,0,false,false,line,true,image,n);
+    }else print_line(c,"No valid ELF entry, missing dependency, bad group or insufficient memory.");
+    if(image)kvfree(image);
+    return;
+bad:
+    print_line(c,"Expected a verified /packages file. Try pkg sync and ls /packages.");
+}
diff --git a/kernel/shell/shell.c b/kernel/shell/shell.c
index f8510e9ee032c876278bf31ac9e6bd6e0633766c..313f7eb1372bcaaaeff20d395abe831785d3f9bf 100644
--- a/kernel/shell/shell.c
+++ b/kernel/shell/shell.c
@@ -535,6 +535,7 @@ _Noreturn void shell_run(struct vga_console *console)
 
         copy_string(cwd, session.home);
         if(!session.uid && !session.must_change){
+            packages143_login(console);
             ast_login10(console);
             activity=timer_ticks();
         }
diff --git a/packages/README.md b/packages/README.md
new file mode 100644
index 0000000000000000000000000000000000000000..f83eed43e6361ed76a80c2924c41dc1f975bf8eb
--- /dev/null
+++ b/packages/README.md
@@ -0,0 +1,11 @@
+# NullOS Packaged files
+
+Place NPKG version 2 files here before building. The release builder includes
+these in the signed pkgstore. Launch an ELF member using its package name
+or choose a member with --entry NAME. Dependencies must be installed.
+For archive inputs, put the archive here and specify a regular executable
+member in packages/entries.json, for example {"viewer.tar.xz":"bin/viewer"}.
+The builder validates the archive, selects the member and signs both the
+original archive and an NPKG copy of the selected member. No maintainer
+scripts, links or automatic dependency installation. Existing ELF limits
+apply. Only package inputs you intend to distribute should be placed here.
diff --git a/tools/RELEASE-14.3.md b/tools/RELEASE-14.3.md
new file mode 100644
index 0000000000000000000000000000000000000000..268521af8d14341587d35fcc3082aa36ab77ee86
--- /dev/null
+++ b/tools/RELEASE-14.3.md
@@ -0,0 +1,76 @@
+# NullOS 14.3
+
+Start in a Linux or Codespaces checkout with 14.2 installed. Install ntfs-3g
+and dosfstools on the build host for NTFS generation and filesystem checks.
+The installer uses temporary files and a test key for its tests.
+
+    python3 nullos-14.3.py --check
+    python3 nullos-14.3.py --build 17
+
+Use a new integer serial greater than your existing releases. The minimum
+is 17. The second command applies the patch, runs the local build with the
+existing firmware and private key and generates the signed feed. Keep the
+key on the build host. Use --show to inspect the patch and --undo to reverse
+unmodified source changes. Builds, image files and updates/ are retained.
+Later builds can use bash tools/build-143.sh NEW_SERIAL. NULLOS_FAT_ONLY=1
+explicitly omits NTFS for test builds. A release removing an installed file
+may be rejected by AST, so keep supported formats and package filenames
+consistent across upgrades.
+
+Keep a backup of your working VDI. Publish updates/index with the matching
+Null-*.bundle files together on main. The installer never pushes. Use
+ast update --plan and ast update on the A/B VDI. The 14.2 updater reboots
+after staging a verified newer kernel and flushing the disk. An ISO boot
+alone needs ast update for the signed packages. Check ast version, then
+log in as administrator or prefix each command with sudo.
+
+## Packages
+
+    pkg sync
+    ls /packages
+    lxutils.npkg
+    pkg run lxutils.npkg --entry nview --file /apps/npy/demo.py
+    /packages/lxutils.deb
+    gitmini.pkg.tar.gz --file /apps/npy/demo.py
+    npy.npkg --entry python2 --file /apps/npy/demo.py
+
+The repository packages/ directory is for release inputs. The builder also
+includes four current NPKG v2 packages and two example archives automatically.
+An archive needs an entry in packages/entries.json. For example, with
+viewer.tar.xz and a supported program at bin/viewer, create this JSON file.
+
+    {"viewer.tar.xz":"bin/viewer"}
+
+The builder includes the original archive and creates a companion NPKG.
+On root login or pkg sync, NullOS populates the managed /packages cache
+from the installed signed pkgstore. Keep personal files outside this cache.
+The shell verifies the source and companion, decompresses the NPKG, checks
+its file hashes and dependencies, and sends the chosen ELF to the existing
+loader. The default entry is the first ELF member in manifest order up to
+512 KiB. Use --entry to choose another. Only release-prepared inputs can
+run. No Debian or Arch installation scripts are run. Generic archives use
+.tar, .tar.gz, .tar.xz, .tar.bz2 or .tar.zst. Arch .pkg.tar files require
+.PKGINFO. Zstandard requires zstd on the build host.
+
+Supported targets are NullOS ELF64 and compatible x86-64 Linux static PIEs.
+The supported syscall subset, arguments and time budget are unchanged.
+No automatic Linux libraries, GUI or general Debian package manager.
+The signed store has 16 file slots and 8 MiB total. The defaults use eight
+slots. Each custom NPKG consumes one slot, each archive two. The file limit
+is 1 MiB, with 47 characters per NPKG name or 42 per archive name.
+
+## New disk images
+
+    format fat32 /root/data.img
+    format ntfs /root/windows.img
+    stat /root/data.img
+    stat /root/windows.img
+
+Only fresh .img files directly under /root are accepted. Each file contains
+one 64 MiB filesystem without a partition table and takes a little over
+64 MiB of NullFS free space. The command streams a signed template into
+the new image and verifies the written bytes. Wait for verification.
+The templates come from the formats package. FAT32 is generated by the
+build script. NTFS uses mkntfs on a disposable regular file at build time.
+No USB device or raw disk is a target. Mounting the resulting filesystem
+inside NullOS is outside this release.
diff --git a/tools/build-143.sh b/tools/build-143.sh
new file mode 100644
index 0000000000000000000000000000000000000000..37d415bb2b606d6a1b89929cdf76b9923a07905e
--- /dev/null
+++ b/tools/build-143.sh
@@ -0,0 +1,50 @@
+#!/usr/bin/env bash
+# Build a local signed NullOS ISO and release bundle.
+set -euo pipefail
+cd "$(dirname "$0")/.."
+
+serial=${1:?usage: bash tools/build-143.sh NEW_SERIAL [extra.npkg ...]}
+shift
+
+[[ $serial =~ ^[1-9][0-9]{0,9}$ ]] &&
+    ((serial >= 17 && serial <= 4294967295)) || {
+        echo "Invalid release serial" >&2
+        exit 1
+    }
+
+key="$HOME/.config/nullos/release713.pem"
+test -s "$key" || {
+    echo "Existing signing key missing: $key" >&2
+    exit 1
+}
+
+out="build-143-$serial"
+if [[ -e "$out" ]]; then
+    echo "Build directory already exists: $out. Choose an unused serial." >&2
+    exit 1
+fi
+for file in board-2.bin firmware-6.bin; do
+    test -s "firmware/ath10k/QCA9377/hw1.0/$file" || { echo "Missing firmware $file"; exit 1; }
+done
+python3 tools/formats143.py --check
+mkdir "$out"
+
+export PYTHONDONTWRITEBYTECODE=1
+
+bash userspace/compat/packages.sh "$out" "$serial"
+bash userspace/ch9/build.sh "$out" "$serial"
+bash userspace/npy/build.sh "$out" "$serial"
+python3 tools/packages143.py "$out" "$serial"
+python3 tools/formats143.py "$out" "$serial"
+NULLOS_BUILD_SERIAL="$serial" bash tools/build.sh "$out" 1024
+bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-14.3.iso"
+
+python3 tools/publish10.py "$serial" "$out/NullOS-14.3.iso" \
+    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$out/npy.npkg" "$out/pkgstore.npkg" "$out/formats.npkg" "$@" | sed '/^Copy to Windows:/d; /^For HTTPS hosting/d'
+
+python3 tools/branch10.py "$out/NullPackages.bundle"
+
+python3 tools/feed141.py "$out/https"
+echo "[ OK ] ISO: $out/NullOS-14.3.iso"
+echo "[ OK ] Signed release: $out/NullPackages.bundle"
+echo "[ OK ] Local build only; nothing was published."
diff --git a/tools/checks143.inc b/tools/checks143.inc
new file mode 100644
index 0000000000000000000000000000000000000000..1928e3ab1a4ff07ea9261da99481c9a25c67eda2
--- /dev/null
+++ b/tools/checks143.inc
@@ -0,0 +1,84 @@
+void *kvmalloc(size_t n){return malloc(n);}
+bool kvfree(void *p){free(p);return true;}
+/* The real ELF inspector runs. Stop before handing control to user mode. */
+static unsigned launches;
+static const char *expect143;
+bool keyboard_pop(char *ch){(void)ch;return false;}
+bool user_runtime_run(unsigned ticks){(void)ticks;abort();}
+size_t user_task_snapshot(struct user_task_info *s,size_t n){(void)s;(void)n;return 0;}
+bool user_task_stop(uint64_t id){(void)id;abort();}
+bool user_task_reap(uint64_t id){(void)id;abort();}
+bool spawn89(const void *bytes,size_t n,const struct args89 *a,uint64_t *id){
+    (void)id;
+    assert(n>64 && bytes && a->compat813 && !strcmp(a->argv[0],expect143));
+    if(!strcmp(expect143,"python2"))assert(a->count==2 && a->bytes && a->size);
+    launches++;
+    return false;
+}
+static void launchTest143(const char *leaf,const char *entry,const char *arg){
+    unsigned before=launches;
+    char line[256];strcpy(line,arg);expect143=entry;
+    package143(&console,"/root",leaf,line);
+    if(launches!=before+1){fprintf(stderr,"Failed %s: %s",leaf,log713);abort();}
+}
+static void dump143(const void *data,uint32_t n,void *fp){assert(fwrite(data,1,n,fp)==n);}
+static void imageTest143(const char *type){
+    char args[120],path[80],out[80];
+    snprintf(path,sizeof path,"/root/%s.img",type);
+    snprintf(args,sizeof args,"%s %s",type,path);
+    clearLog();
+    format143(&console,"/root",args);
+    if(!strstr(log713,"created and verified")){fprintf(stderr,"%s",log713);abort();}
+    assert(nullfs_mount() && nullfs_directory_init());
+    snprintf(args,sizeof args,"%s %s",type,path);
+    readonly12=true;
+    format143(&console,"/root",args);
+    assert(strstr(log713,"already exists"));
+    readonly12=false;
+    snprintf(out,sizeof out,"%s.out",type);
+    FILE *fp=fopen(out,"wb");assert(fp);
+    assert(nullfs_stream_file(path,dump143,fp));fclose(fp);
+    assert(nullfs_unlink(path));
+}
+int main(void){
+    disk=fopen("scratch.img","r+b");assert(disk);
+    assert(nullfs_mount() && nullfs_directory_init() && rootfs_init());
+    check(17,false,false,"Installed pkgstore");
+    assert(sync143(&console));
+    readonly12=true;assert(sync143(&console));readonly12=false;
+    clearLog();
+    launchTest143("lxutils.npkg","lprobe","");
+    launchTest143("/packages/lxutils.deb","lprobe","");
+    launchTest143("test.tar.gz","probe","");
+    launchTest143("test.tar.xz","probe","");
+    launchTest143("test.pkg.tar","probe","");
+    launchTest143("gitmini.pkg.tar.gz","hash-object","");
+    launchTest143("npy.npkg","python2","--entry python2 --file /apps/npy/demo.py");
+    Info85 v;
+    char path[100],entry[48];
+    assert(store143(&console,&v) && bound143(&v,"lxutils.deb",path));
+    assert(bound143(&v,"lxutils.deb.npkg",path));
+    unsigned size,n;
+    uint8_t *raw=read89(path,1048576,&size),*image=malloc(524288);
+    assert(raw && image && extract143(raw,size,"",image,&n,entry) && !strcmp(entry,"lprobe"));
+    assert(nsame("/apps/lxutils/lprobe",image,n));
+    assert(!extract143(raw,size,"missing",image,&n,entry));
+    assert(!extract143(raw,size-1,"",image,&n,entry));
+    raw[size-1]^=1;assert(!extract143(raw,size,"",image,&n,entry));free(raw);
+    assert(bound143(&v,"npy.npkg",path));
+    raw=read89(path,1048576,&size);
+    assert(raw && extract143(raw,size,"python2",image,&n,entry));
+    assert(nsame("/apps/npy/python2",image,n));
+    free(raw);free(image);
+    assert(nullfs_write_file("/packages/lxutils.deb","edit",4));
+    assert(!bound143(&v,"lxutils.deb",path));
+    char bad[]="fat32 /dev/sda.img";
+    readonly12=true;
+    format143(&console,"/root",bad);
+    readonly12=false;
+    assert(!exists85("/dev/sda.img"));
+    imageTest143("fat32");
+    if(exists85("/apps/formats/ntfs.seed"))imageTest143("ntfs");
+    fclose(disk);
+    puts("PASS: signed store install, cache, extracted ELF bytes, damage rejection, image writes, remount and no overwrite");
+}
diff --git a/tools/formats143.py b/tools/formats143.py
new file mode 100644
index 0000000000000000000000000000000000000000..0e39e27003f9396008f8af72a78f1062dc6e69b7
--- /dev/null
+++ b/tools/formats143.py
@@ -0,0 +1,73 @@
+"""Build compact filesystem templates for the NullOS image writer."""
+import os,shutil,struct,subprocess as sp,sys,tempfile
+from pathlib import Path
+import npkg
+from npkg import need
+SIZE=64*1024*1024
+BLOCK=4092
+COUNT=(SIZE+BLOCK-1)//BLOCK
+def utility(name):
+    return shutil.which(name,path=os.defpath+':/usr/sbin:/sbin:'+os.environ.get('PATH',''))
+def fat32(path):
+    sectors=SIZE//512
+    fat=1024
+    clusters=sectors-32-2*fat
+    need(65525<=clusters and clusters+2<=fat*128,'invalid FAT geometry')
+    boot=bytearray(512)
+    boot[:11]=b'\xeb\x58\x90NULLOS  '
+    struct.pack_into('<HBHBHHBHHHII',boot,11,512,1,32,2,0,0,248,0,63,255,0,sectors)
+    struct.pack_into('<IHHIHH',boot,36,fat,0,0,2,1,6)
+    struct.pack_into('<BBBI11s8s',boot,64,128,0,41,0x14300001,b'NO NAME    ',b'FAT32   ')
+    boot[90:94]=b'\xfa\xf4\xeb\xfd'
+    boot[510:]=b'\x55\xaa'
+    info=bytearray(512)
+    struct.pack_into('<I',info,0,0x41615252)
+    struct.pack_into('<III',info,484,0x61417272,clusters-1,3)
+    struct.pack_into('<I',info,508,0xaa550000)
+    with path.open('xb') as f:
+        f.truncate(SIZE)
+        for sector in (0,6):
+            f.seek(sector*512);f.write(boot);f.write(info)
+        for sector in (32,32+fat):
+            f.seek(sector*512);f.write(struct.pack('<III',0x0ffffff8,0xffffffff,0x0fffffff))
+    if utility('fsck.fat'):sp.run([utility('fsck.fat'),'-n',path],check=True)
+def ntfs(path):
+    with path.open('xb') as f:f.truncate(SIZE)
+    sp.run([utility('mkntfs'),'-F','-Q','-s','512','-c','4096','-p','0','-H','255','-S','63','-L','NULLDATA',path],check=True)
+    if utility('ntfsfix'):sp.run([utility('ntfsfix'),'-n',path],check=True)
+def encode(path,kind):
+    need(path.stat().st_size==SIZE,'unexpected image size')
+    if utility('blkid'):
+        fmt=sp.check_output([utility('blkid'),'-p','-s','TYPE','-o','value',path]).strip()
+        need(fmt=={'fat32':b'vfat','ntfs':b'ntfs'}[kind],'bad filesystem type')
+    buf=bytearray(struct.pack('>4sII',b'F143' if kind=='fat32' else b'N143',SIZE,COUNT))
+    zero=bytes(BLOCK)
+    payload=bytearray()
+    with path.open('rb') as f:
+        for i in range(COUNT):
+            part=f.read(BLOCK)
+            buf+=struct.pack('>I',len(payload))
+            if part!=zero[:len(part)]:
+                enc=npkg.compress(part)
+                need(npkg.decompress(enc,len(part))==part,'compression mismatch')
+                payload+=enc
+    buf+=struct.pack('>I',len(payload))+payload
+    need(len(buf)<=1048576,'template too large')
+    return bytes(buf)
+def build(out,serial,fat_only=False):
+    files={}
+    with tempfile.TemporaryDirectory() as td:
+        for kind,writer in [('fat32',fat32),('ntfs',ntfs)]:
+            if kind=='ntfs' and fat_only:continue
+            image=Path(td)/(kind+'.img')
+            writer(image)
+            files[kind+'.seed']=encode(image,kind)
+            print('[ IMAGE ]',kind,len(files[kind+'.seed']),'bytes packed')
+    data=npkg.pack2('formats',serial,files,{})
+    npkg.unpack2(data)
+    (out/'formats.npkg').write_bytes(data)
+if __name__=='__main__':
+    fat_only=os.environ.get('NULLOS_FAT_ONLY')=='1'
+    if not fat_only and not utility('mkntfs'):
+        sys.exit('Install ntfs-3g on your build host first, or explicitly set NULLOS_FAT_ONLY=1 for a FAT32-only build.')
+    if sys.argv[1:]!=['--check']:build(Path(sys.argv[1]),int(sys.argv[2]),fat_only)
diff --git a/tools/model10.c b/tools/model10.c
index e7bd8e483485d388d12aae351a3052d5ba282e52..2892d54d3febe925035b81ea521df33685492d3e 100644
--- a/tools/model10.c
+++ b/tools/model10.c
@@ -10,7 +10,13 @@
 #include "kernel/fs/rootfs.h"
 static FILE *disk;
 static bool readonly12;
-uint32_t ata_sector_count(void){return 96*2048;}
+uint32_t ata_sector_count(void){return
+#ifdef TEST143
+    160*2048;
+#else
+    96*2048;
+#endif
+}
 bool ata_read_sector(uint32_t lba,void *out){
     assert(lba>=ATA_FS_START && lba<ata_sector_count());
     return !fseek(disk,lba*512L,SEEK_SET) && fread(out,512,1,disk)==1;
@@ -86,7 +92,9 @@ static void check(unsigned serial,bool dry,bool login,const char *want){
     if(strstr(log713,"[FAILED]"))assert(!strstr(log713,"[  OK  ]"));
     assert(!busy);
 }
-#ifndef DIRECT12
+#ifdef TEST143
+#include "checks143.inc"
+#elif !defined(DIRECT12)
 int main(void){
     disk=fopen("scratch.img","r+b");assert(disk);
     assert(nullfs_mount() && nullfs_directory_init());nf_load();assert(rootfs_init());
diff --git a/tools/npkg_import.py b/tools/npkg_import.py
index f3a790909c027a88d6242ec4a03d69755b10be19..2317c4a18f45af75ec238617dc713ff5f14978c3 100644
--- a/tools/npkg_import.py
+++ b/tools/npkg_import.py
@@ -50,11 +50,13 @@ def select(src,members):
     wanted={clean(x) for x in members}
     need(len(wanted)==len(members) and 1<=len(wanted)<=16,'choose 1..16 distinct files')
     raw=npkg.read2(src,CAP)
-    arch=src.suffix!='.deb'
+    arch=any(src.name.endswith('.pkg.tar'+x) for x in EXT)
     if arch:
-        need(any(src.name.endswith('.pkg.tar'+x) for x in EXT),'expected .deb or .pkg.tar[.gz/.xz/.bz2/.zst]')
         payload,ext=raw,src.name.rsplit('.pkg.tar',1)[1]
-    else: payload,ext=deb(raw)
+    elif src.suffix=='.deb': payload,ext=deb(raw)
+    else:
+        need(any(src.name.endswith('.tar'+x) for x in EXT),'expected a Debian or tar package')
+        payload,ext=raw,src.name.rsplit('.tar',1)[1]
     files={};seen=set();total=0;metadata=False
     with tarfile.open(fileobj=io.BytesIO(expand(payload,ext)),mode='r:') as tar:
         for index,entry in enumerate(tar):
diff --git a/tools/packages143.py b/tools/packages143.py
new file mode 100644
index 0000000000000000000000000000000000000000..6c272bee5cc750287f8704f48177a88c18a69fa3
--- /dev/null
+++ b/tools/packages143.py
@@ -0,0 +1,45 @@
+"""Assemble the signed launch store. Never run code from archive inputs."""
+import json,sys,tarfile
+from pathlib import Path
+import npkg,npkg_import
+from npkg import need
+SUFFIXES=('.deb',)+tuple('.tar'+ext for ext in npkg_import.EXT)
+def archive(src,member,rev,tag):
+    files=npkg_import.select(src,[member])
+    elf=next(iter(files.values()))
+    need(elf.startswith(b'\x7fELF\x02\x01') and len(elf)<=524288,'choose a supported ELF64 executable')
+    return npkg.pack2(tag,rev,files,{})
+def build(out,rev,root=Path('packages')):
+    config=root/'entries.json'
+    need(not root.is_symlink() and not config.is_symlink(),'use a real packages folder and config')
+    entries=json.loads(config.read_text()) if config.exists() else {}
+    need(isinstance(entries,dict),'entries.json must map archives to member paths')
+    files={}
+    def add(name,raw):
+        need(npkg.valid(name,False) and name not in files and 0<len(raw)<=1048576,'duplicate, invalid or >1 MiB: '+name)
+        files[name]=raw
+    def include(src,member=None):
+        raw=npkg.read2(src,1048576)
+        if src.suffix=='.npkg':
+            name,_,_,_,_,_=npkg.unpack2(raw)
+            need(name!='pkgstore','recursive store')
+        else:
+            need(src.name.endswith(SUFFIXES) and isinstance(member,str),'missing archive member for '+src.name)
+            add(src.name+'.npkg',archive(src,member,rev,'archive'+str(len(files))))
+        add(src.name,raw)
+    for pkg in ('lxutils','gitmini','posix9','npy'):
+        include(out/(pkg+'.npkg'))
+    include(out/'lxutils.deb','usr/bin/lprobe')
+    include(out/'gitmini.pkg.tar.gz','usr/bin/hash-object')
+    for f in sorted(root.iterdir()):
+        if f.suffix=='.npkg':include(f)
+        elif f.name.endswith(SUFFIXES):include(f,entries.pop(f.name,None))
+    need(not entries,'unknown archive entries: '+str(list(entries)))
+    need(len(files)<=16,'pkgstore limit 16 members (each archive occupies two)')
+    blob=npkg.pack2('pkgstore',rev,files,{})
+    npkg.unpack2(blob)
+    (out/'pkgstore.npkg').write_bytes(blob)
+    print('[ PACKAGES ]',', '.join(files))
+if __name__=='__main__':
+    try:build(Path(sys.argv[1]),int(sys.argv[2]))
+    except (ValueError,OSError,tarfile.TarError,EOFError) as e:sys.exit('Packaging failed: '+str(e))
diff --git a/tools/test-143.py b/tools/test-143.py
new file mode 100644
index 0000000000000000000000000000000000000000..9a3f79b0a245a09b56657c3a98d53de453fb4135
--- /dev/null
+++ b/tools/test-143.py
@@ -0,0 +1,72 @@
+"""Exercise the real importer and shell filesystem code on disposable data."""
+from pathlib import Path
+import io,json,shutil,subprocess as sp,tempfile,tarfile,sys,struct
+import packages143,formats143,npkg,npkg_import
+
+def run(*args,**kw):sp.run(args,check=True,timeout=150,**kw)
+def suite(t):
+    d=t/'17';d.mkdir()
+    for script in ['compat/packages','ch9/build','npy/build']:
+        run('bash','userspace/'+script+'.sh',d,'17')
+    root=t/'packages';root.mkdir()
+    files={}
+    for suffix,mode in [('tar.gz','w:gz'),('tar.xz','w:xz'),('pkg.tar','w')]:
+        leaf='test.'+suffix
+        with tarfile.open(root/leaf,mode) as a:
+            if suffix=='pkg.tar':a.add(d/'arch/.PKGINFO',arcname='.PKGINFO')
+            a.add(d/'lprobe',arcname='bin/probe')
+        files[leaf]='bin/probe'
+    (root/'entries.json').write_text(json.dumps(files))
+    (root/'extra.npkg').write_bytes((d/'lxutils.npkg').read_bytes())
+    packages143.build(d,17,root)
+    for bad in ['../bin/probe','/bin/probe','link']:
+        with tarfile.open(t/'bad.tar','w') as a:
+            member=tarfile.TarInfo(bad)
+            if bad=='link':member.type=tarfile.SYMTYPE;member.linkname='bin/probe'
+            a.addfile(member,io.BytesIO())
+        try:npkg_import.select(t/'bad.tar',['link'])
+        except ValueError:pass
+        else:raise AssertionError(bad)
+    fat_only=not formats143.utility('mkntfs')
+    if fat_only:print('[ SKIP ] NTFS integration requires ntfs-3g',flush=True)
+    formats143.build(d,17,fat_only)
+    key=t/'mock.pem'
+    run('openssl','genrsa','-out',key,'2048',stderr=sp.DEVNULL)
+    m=sp.check_output(['openssl','rsa','-in',key,'-noout','-modulus'],text=True).strip().split('=')[1]
+    (t/'release_key.h').write_text('static const uint8_t modulus713[256]={'+','.join(map(str,bytes.fromhex(m)))+'};\n')
+    shutil.copyfile('kernel/security/release.c',t/'release.c')
+    msg=b'NUL7'+struct.pack('>I',17)
+    for name in ['lxutils','npy','pkgstore','formats']:
+        _,rev,meta,_,_,parts=npkg.unpack2((d/(name+'.npkg')).read_bytes())
+        msg+=npkg.repo.ROW.pack(name.encode(),rev,len(meta),npkg.repo.sha(meta))
+        (d/('GET '+name)).write_bytes(meta)
+        for part,blob in parts.items():
+            k,b,_=part.split('.')
+            (d/('B '+k+' '+b)).write_bytes(blob)
+    sig=sp.check_output(['openssl','dgst','-sha256','-sign',key],input=msg)
+    (d/'INDEX').write_bytes(msg+sig)
+    (d/'U START').write_bytes(b'R');(d/'U SOURCE').write_bytes(b'fixture')
+    run('bash','userspace/native/native.sh',t)
+    run('gcc','-DTEST143','-std=c11','-Wall','-Wextra','-Werror','-m64','-Os','-mgeneral-regs-only',
+        '-no-pie','-fdata-sections','-ffunction-sections','-Wl,--gc-sections','-I.','-Ikernel/security',
+        'tools/model10.c',t/'release.c','kernel/security/crypto.c','kernel/fs/directory.c',
+        'kernel/process/native.c','kernel/process/elf.c',t/'libnull.so.blob.o',t/'nread.blob.o',
+        '-Wl,-z,noexecstack','kernel/fs/nullfs.c','kernel/fs/remove.c','kernel/fs/rootfs.c','-o',t/'suite')
+    with (t/'scratch.img').open('wb') as f:f.truncate(160*1024**2)
+    run(sys.executable,'tools/format-nullfs.py',t/'scratch.img')
+    run(t/'suite',cwd=t)
+    for kind,fmt in [('fat32','vfat'),('ntfs','ntfs')]:
+        if kind=='ntfs' and fat_only:continue
+        image=t/(kind+'.out')
+        assert image.stat().st_size==formats143.SIZE
+        with image.open('rb') as f:
+            sector=f.read(512)
+            assert sector[510:]==b'\x55\xaa'
+            f.seek(6*512 if kind=='fat32' else formats143.SIZE-512)
+            assert f.read(512)==sector
+        if formats143.utility('blkid'):
+            assert sp.check_output([formats143.utility('blkid'),'-p','-s','TYPE','-o','value',image]).strip()==fmt.encode()
+        check=formats143.utility('fsck.fat' if kind=='fat32' else 'ntfsfix')
+        if check:run(check,'-n',image)
+        print('PASS: guest-created',kind,'image')
+with tempfile.TemporaryDirectory() as tmp:suite(Path(tmp))
'''.encode()

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,subprocess.CalledProcessError) as error:
        sys.exit('[ FAILED ] '+str(error))

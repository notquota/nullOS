#!/usr/bin/env python3
"""NullOS 14.1 | release 14.0 (ccc8180) | Linux / Codespaces.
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
    need(hashlib.sha256(DIFF).hexdigest()=='5088985ec1c9e9f8d6ec5ac61e1803b778443e7d43a2a05064f7c85239e24721','Damaged installer')
    if args.show:
        sys.stdout.buffer.write(DIFF)
        return
    root=Path.cwd()
    need((root/'tools/build-13.sh').is_file(),'Run at the release 14.0 repo root.')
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
        need(15<=serial<=4294967295,'Use an unused integer release serial >=15.')
        need(not any(p.is_dir() for p in root.glob(f'build-*-{serial}')),'Build serial already used locally.')
        need((Path.home()/'.config/nullos/release713.pem').is_file(),'Local signing key unavailable.')
        for name in ['firmware-6.bin','board-2.bin']:
            need((root/'firmware/ath10k/QCA9377/hw1.0'/name).is_file(),'Missing local Wi-Fi firmware '+name)
    with tempfile.TemporaryDirectory(prefix='nullos-141-') as stage:
        for d in ('boot','kernel','tools','userspace'):
            shutil.copytree(d,Path(stage)/d,ignore=shutil.ignore_patterns(
                '__pycache__','*.img','*.iso','*.pem','*.bundle','*.vdi'))
        if not installed:
            result=patch(stage)
            need(result.returncode==0,result.stderr.decode())
        for test in ['test-11.py','test-12.py']:
            print('[ TEST ]',test,flush=True)
            subprocess.run([sys.executable,'-B','tools/'+test],check=True,cwd=stage,
                           env=dict(os.environ,PYTHONOPTIMIZE='0',PYTHONDONTWRITEBYTECODE='1'))
    if args.check:
        print('[ OK ] Tests passed. Source tree unchanged.')
        return
    if not installed:
        result=patch(root)
        need(result.returncode==0,result.stderr.decode())
    print('[ OK ] 14.1 sources installed. Undo with --undo.',flush=True)
    if args.build is not None:
        subprocess.run(['bash','tools/build-141.sh',str(args.build)],check=True)
    else:
        print('Next: bash tools/build-141.sh NEW_SERIAL')

DIFF=r'''diff --git a/kernel/drivers/https12.c b/kernel/drivers/https12.c
index 0fdde0bb0093e0ce7863fb4c512e1af02d2c8f2a..427ccfbca37abdc81a7b7a27df480f2495c61aa8 100644
--- a/kernel/drivers/https12.c
+++ b/kernel/drivers/https12.c
@@ -157,7 +157,7 @@ static const char *begin12(const char *leaf,unsigned cap){
 }
 const char *https12_get(const char *leaf,uint8_t *out,unsigned cap,unsigned *size){
     *size=0;
-    bool index=same(leaf,"index.bin");
+    bool index=same(leaf,"index") || same(leaf,"index.bin");
     if(index)site12=0;
     const char *e=begin12(leaf,cap);
     if(e && index && sizeof hosts12/sizeof hosts12[0]>1 && !h12.connected){
diff --git a/kernel/fs/rootfs.c b/kernel/fs/rootfs.c
index 0e981e5cbdb3b757fdb0aefbcc538373335d95f3..5ee4bd3eb8463ad1bdc4c7e7cec3d57bd688a0e3 100644
--- a/kernel/fs/rootfs.c
+++ b/kernel/fs/rootfs.c
@@ -31,6 +31,8 @@ bool rootfs_init(void)
         "/usr/share",
         "/var/cache",
         "/var/tmp",
+        "/kernel",
+        "/kernel/updates",
         "/apps"
     };
 
diff --git a/kernel/security/release.c b/kernel/security/release.c
index e509e21da585697e6ab87f80f4a339e4349bcb04..e6bd5462724cf52b381eba9bc1222db634bf1862 100644
--- a/kernel/security/release.c
+++ b/kernel/security/release.c
@@ -55,6 +55,10 @@ static bool signed713(const uint8_t *data,unsigned len)
         if(result.word[63-i]!=be713(encoded+4*i)) return false;
     return true;
 }
+bool feed_signature141(const uint8_t *data,unsigned n)
+{
+    return n>=264 && be713(data)==0x4e313431 && signed713(data,n-256);
+}
 static bool valid713(const uint8_t *r)
 {
     bool ended=false;
diff --git a/kernel/security/release.h b/kernel/security/release.h
index 2c6c7a6b7f67e6b315e28498f07d54ecdbc20b9a..2946a89636f2aba11871f6915ae846243bbf8622 100644
--- a/kernel/security/release.h
+++ b/kernel/security/release.h
@@ -3,6 +3,7 @@
 #include <stdbool.h>
 enum {CAT_MAX=8+16*64+256, ITEM_MAX=262144};
 void sha713(const uint8_t *,unsigned,uint8_t [32]);
+bool feed_signature141(const uint8_t *data,unsigned n);
 bool catalog_ok(const uint8_t *data,unsigned n);
 bool payload_ok(const uint8_t *row,const uint8_t *data,unsigned n);
 static inline unsigned be713(const uint8_t *p)
diff --git a/kernel/shell/ast.inc b/kernel/shell/ast.inc
index 5f4f0f79965623c4d8a1ad54cb4f217e667eb6f8..275a7cf92d66a028b897b140f72b96de21625781 100644
--- a/kernel/shell/ast.inc
+++ b/kernel/shell/ast.inc
@@ -237,9 +237,9 @@ static void ast_run(struct vga_console *c,const struct shell_session *s,
     if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
     if(*rest) {ast_reference(c,arg);return;}
     if(equal(arg,"version") || equal(arg,"--version")) {
-        print_line(c,"AST 3.0  |  NullOS 12.0  |  net 12  |  x86_64");
+        print_line(c,"AST 3.0  |  NullOS 14.1  |  net 12  |  x86_64");
 #if defined(NULLOS_BUILD_SERIAL) && NULLOS_BUILD_SERIAL
-        metric(c,"Kernel build: ",NULLOS_BUILD_SERIAL);
+        metric(c,"Kernel build: 14.1  |  release serial: ",NULLOS_BUILD_SERIAL);
 #endif
     } else if(equal(arg,"info")) {
         ast_heading(c,"NullOS x86_64");
diff --git a/kernel/shell/boot11.inc b/kernel/shell/boot11.inc
index 2d8685e5fc8ad4c04463e072f44f85a8de82bb15..8bab4e12bd95686872214430a29de5448d83a1c9 100644
--- a/kernel/shell/boot11.inc
+++ b/kernel/shell/boot11.inc
@@ -4,8 +4,7 @@ static unsigned size12 __attribute__((section(".data")))=0;
 static bool fetch11(void *ctx,unsigned serial,unsigned block,uint8_t *out,unsigned want)
 {
     if(!helper12){
-        const char *err=block?0:https12_start("system.bin",size12);
-        if(!err)err=https12_part(out,want);
+        const char *err=iso141(serial,block,out,want);
         if(err)print_line(ctx,err);
         return !err;
     }
diff --git a/kernel/shell/commands.c b/kernel/shell/commands.c
index 5625afbb1d2cab143996e683d77454f8646e9b96..06c623b8c13c8ff703f96e099b82cf115707dbd3 100644
--- a/kernel/shell/commands.c
+++ b/kernel/shell/commands.c
@@ -1547,6 +1547,9 @@ bool commands_execute(
     if(ip_cmd(console,line,argument)) return true;
     if (equal(line,"ast")) {
         ast_run(console,session,cfg,argument,cwd);
+#ifndef NULLOS_77_TEST
+        release141();f141.len=0;
+#endif
         return true;
     }
     if (!*argument && (equal(line,"cat") || equal(line,"stat") ||
diff --git a/kernel/shell/direct12.inc b/kernel/shell/direct12.inc
index 8952b3612918b83473e1ac874528e58d325faa2e..320cba92bf60c4c8102b3cc81e1eaa0f4e9415a1 100644
--- a/kernel/shell/direct12.inc
+++ b/kernel/shell/direct12.inc
@@ -1,5 +1,6 @@
 #ifndef NULLOS_77_TEST
 #include "../drivers/https12.h"
+#include "../updates/feed141.inc"
 static bool helper12 __attribute__((section(".data")))=false;
 /* Map the existing signed-catalog client to release filenames. Pass only
  * legacy application requests (not update failures) to the old relay. */
@@ -26,7 +27,7 @@ static bool direct12(struct vga_console *c,const char *q,unsigned limit,unsigned
         copy_string(leaf+i,block?".blk":".bin");
     }
     if(progress){vga_write(c,"HTTPS: ");print_line(c,leaf);}
-    const char *e=https12_get(leaf,bytes713+4,limit,n);
+    const char *e=item141(leaf,bytes713+4,limit,n);
     if(!e)return true;
     print_line(c,origin12());
     if(tls_error12())metric(c,"TLS status: ",tls_error12());
diff --git a/kernel/shell/update10.inc b/kernel/shell/update10.inc
index 282b23096242d90082a0f0a6ea6039ce4842ec74..ab8e6cd504d4a05d6ed6c4c5c4eceb05385731ea 100644
--- a/kernel/shell/update10.inc
+++ b/kernel/shell/update10.inc
@@ -99,6 +99,10 @@ static bool plan10(void)
             const uint8_t *r=index713+at;
             const char *name=(const char *)r;
             if(equal(name,"system")) continue;
+#ifndef NULLOS_77_TEST
+            /* Raw files remain available to explicit package commands. */
+            if(!helper12 && !record141((at-8)/64)[85]){other++;continue;}
+#endif
             bool seen=false;
             for(unsigned i=0;i<tx85.count;i++) if(equal(name,tx85.nodes[i].now.name)) seen=true;
             if(seen) continue;
@@ -301,13 +305,25 @@ static void update10(struct vga_console *c,const char *cwd,bool preview,bool log
 #endif
         return;
     }
+#ifndef NULLOS_77_TEST
+    f141.preview=preview;
+    if(ok && !preview && !helper12 && up10.refresh)prune141();
+#endif
     ok=ok && plan10() && (preview || apply10());
+#ifndef NULLOS_77_TEST
+    release141();f141.preview=false;
+#endif
     finish10();tx85.progress=0;
     if(!ok) tag10(c,false,"Update stopped. Check messages above.");
     else if(preview) print_line(c,"Preview only. No packages or ISO written.");
 #ifndef NULLOS_77_TEST
-    else if(up10.mode=='V') stage11(c);
-    else history12(c,up10.serial,"packages checked");
+    else if(up10.mode=='V'){
+        Boot11 b;
+        if(!helper12 && !tx85.used && !up10.refresh && boot_info11(&b) &&
+           b.revision[b.running]==up10.serial) return;
+        stage11(c);
+    }
+    else if(tx85.used || up10.refresh)history12(c,up10.serial,"packages checked");
     if(!ok && !preview && up10.serial)history12(c,up10.serial,"update failed");
 #endif
 }
diff --git a/kernel/updates/feed141.inc b/kernel/updates/feed141.inc
new file mode 100644
index 0000000000000000000000000000000000000000..fead89ceb149bb2874139e8c47b27034176c484a
--- /dev/null
+++ b/kernel/updates/feed141.inc
@@ -0,0 +1,185 @@
+/* N141 | catalog size (BE32) | signed NUL7 | one 86-byte record per
+ * catalog row | RSA signature. Each bundle repeats this index before
+ * its hashed manifest and length-prefixed blocks (or the raw ISO). */
+#include "../mm/pmm.h"
+#define CACHE141 "/kernel/updates/"
+enum { MAP141=8+CAT_MAX+16*86+256 };
+static struct {
+    uint8_t map[MAP141];
+    unsigned len,cat,pages,active;
+    uint8_t *data;
+    bool preview;
+} f141 __attribute__((section(".data")))={0};
+
+static void release141(void){
+    for(unsigned j=0;j<f141.pages;j++)
+        (void)pmm_free_page((uint64_t)(uintptr_t)f141.data+4096ull*j);
+    f141.pages=0;f141.data=0;
+}
+static const uint8_t *record141(unsigned i){
+    return f141.map+8+f141.cat+86*i;
+}
+static bool name141(const char *s){
+    unsigned n=0;
+    while(n<49 && s[n]){
+        char c=s[n++];
+        if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||
+             c=='-'||c=='_'||c=='.'))return false;
+    }
+    if(n<13 || n>48 || !crypto_equal((const uint8_t*)s,(const uint8_t*)"Null-",5)
+       || !equal(s+n-7,".bundle"))return false;
+    for(;n<49;n++)if(s[n])return false;
+    return true;
+}
+static const char *index141(void){
+    unsigned n;
+    release141();f141.len=0;
+    const char *e=https12_get("index",f141.map,MAP141,&n);
+    if(e)return e;
+    if(!feed_signature141(f141.map,n))return "Rejected update listing signature.";
+    unsigned cat=be713(f141.map+4);
+    if(cat>CAT_MAX || cat<328 || cat+264>n || !catalog_ok(f141.map+8,cat))
+        return "Invalid embedded catalog.";
+    unsigned count=(cat-264)/64;
+    if(n!=264+cat+count*86)return "Wrong bundle count.";
+    f141.cat=cat;
+    for(unsigned i=0;i<count;i++){
+        const uint8_t *r=record141(i),*row=f141.map+16+64*i;
+        unsigned z=be713(r+49);
+        bool iso=equal((const char*)row,"system");
+        if(r[85]>1 || !name141((const char*)r) || z<be713(row+28) ||
+           z>(iso?24u*1024*1024-1536:9u*1024*1024) || (iso && z!=be713(row+28)))
+            return "Invalid bundle name or size.";
+        for(unsigned j=0;j<i;j++)if(crypto_equal(r,record141(j),49))return "Duplicate bundle.";
+    }
+    f141.len=n;return 0;
+}
+static bool valid141(const uint8_t *r){
+    uint8_t h[32];
+    if(!crypto_equal(f141.data,f141.map,f141.len))return false;
+    sha713(f141.data+f141.len,be713(r+49),h);
+    return crypto_equal(h,r+53,32);
+}
+/* NullFS has 56 entries per directory. Reclaim only cached files whose
+ * first block has a valid older listing authenticating that exact name. */
+static void prune141(void){
+    static uint8_t first[NULLFS_BLOCK_SIZE] __attribute__((section(".data")))={0};
+    for(unsigned slot=0;slot<NULLFS_ROOT_ENTRIES;slot++){
+        struct nullfs_entry ent;
+        if(!nullfs_entry_at_path("/kernel/updates",slot,&ent) || ent.type!=NULLFS_FILE ||
+           ent.size<328 || !nullfs_read_block(ent.first_block,first))continue;
+        const uint8_t *p=first+4;
+        unsigned cat=be713(p+4);
+        if(cat<328 || cat>CAT_MAX || (cat-264)%64 ||
+           be713(p+12)>=be713(f141.map+12))continue;
+        unsigned count=(cat-264)/64,n=264+cat+count*86;
+        if(ent.size<=n || !feed_signature141(p,n))continue;
+        for(unsigned j=0;j<count;j++){
+            const uint8_t *r=p+8+cat+j*86;
+            if(name141((const char*)r) && equal(ent.name,(const char*)r) &&
+               ent.size-n==be713(r+49)){
+                char file[80]=CACHE141;
+                copy_string(file+length(file),ent.name);
+                (void)nullfs_unlink(file);
+                break;
+            }
+        }
+    }
+}
+static const char *load141(unsigned i){
+    if(f141.data && f141.active==i)return 0;
+    release141();
+    const uint8_t *r=record141(i);
+    unsigned size=f141.len+be713(r+49),pages=(size+4095)/4096;
+    uint64_t a;
+    if(!pmm_run11(pages,&a))return "Insufficient contiguous RAM for bundle.";
+    f141.pages=pages;f141.data=(uint8_t*)(uintptr_t)a;f141.active=i;
+    char path[80]=CACHE141;
+    copy_string(path+length(path),(const char*)r);
+    uint32_t n;
+    if(nullfs_read_file(path,f141.data,size,&n) && n==size && valid141(r))return 0;
+    const char *err=https12_get((const char*)r,f141.data,size,&n);
+    if(!err && (n!=size || !valid141(r)))err="Rejected bundle signature, size or digest.";
+    if(!err && !f141.preview){
+        struct nullfs_entry ent;
+        if((!nullfs_lookup(path,&ent) && !nullfs_create_entry(path,NULLFS_FILE,0)) ||
+           !nullfs_write_file(path,f141.data,size) ||
+           !nullfs_read_file(path,f141.data,size,&n) || n!=size || !valid141(r))
+            err="Update cache write/readback failed. Check /kernel/updates and free space.";
+    }
+    if(err)release141();
+    return err;
+}
+static const char *item141(const char *leaf,uint8_t *out,unsigned limit,unsigned *n){
+    if(equal(leaf,"index.bin")){
+        const char *err=index141();
+        if(err)return err;
+        if(f141.cat>limit)return "Catalog too large.";
+        *n=f141.cat;
+        for(unsigned j=0;j<*n;j++)out[j]=f141.map[8+j];
+        return 0;
+    }
+    if(!f141.len){
+        const char *err=index141();
+        if(err)return err;
+    }
+    if(!crypto_equal(f141.map+8,index713,f141.cat))return "Feed changed. Run ast update.";
+    for(unsigned i=0;i<(f141.cat-264)/64;i++){
+        const uint8_t *row=f141.map+16+64*i;
+        const char *name=(const char*)row;
+        unsigned k=length(name),doc=be713(row+28);
+        if(length(leaf)<=k || leaf[k]!='.' || !crypto_equal(row,(const uint8_t*)leaf,k))continue;
+        const char *tail=leaf+k+1;
+        bool manifest=equal(tail,"bin");
+        if(manifest && doc<=limit && !equal(name,"system")){
+            char p[48]="/apps/";
+            copy_string(p+6,name);copy_string(p+6+k,"/.npkg");
+            if(nullfs_read_file(p,out,doc,n) && payload_ok(row,out,*n))return 0;
+        }
+        const char *err=load141(i);
+        if(err)return err;
+        const uint8_t *b=f141.data+f141.len;
+        unsigned off=0,size=doc,total=be713(record141(i)+49);
+        if(!manifest){
+            unsigned block=0;
+            if(*tail<'0'||*tail>'9')return "Bad block number.";
+            while(*tail>='0' && *tail<='9'){
+                if(block>9999)return "Block out of range.";
+                block=10*block+(*tail++-'0');
+            }
+            if(!equal(tail,".blk"))return "Bad block leaf.";
+            off=doc;
+            for(unsigned j=0;;j++){
+                if(total-off<4)return "Block missing.";
+                size=be713(b+off);off+=4;
+                if(!size || size>32737 || size>total-off)return "Invalid block size.";
+                if(j==block)break;
+                off+=size;
+            }
+        }
+        if(size>limit)return "Bundle item too large.";
+        for(unsigned j=0;j<size;j++)out[j]=b[off+j];
+        *n=size;return 0;
+    }
+    return "Item absent from signed listing.";
+}
+static const char *iso141(unsigned serial,unsigned block,uint8_t *out,unsigned want){
+    if(!block){
+        const char *e=index141();
+        if(e)return e;
+    }
+    if(!f141.len || be713(f141.map+12)!=serial ||
+       !crypto_equal(f141.map+8,index713,f141.cat))return "System catalog changed.";
+    for(unsigned i=0;i<(f141.cat-264)/64;i++){
+        if(!equal((const char*)f141.map+16+64*i,"system"))continue;
+        unsigned size=be713(record141(i)+49);
+        if(block>size/65536 || want>size-block*65536)return "ISO range rejected.";
+        const char *err=load141(i);
+        if(err)return err;
+        const uint8_t *p=f141.data+f141.len+block*65536;
+        for(unsigned j=0;j<want;j++)out[j]=p[j];
+        if(block*65536+want==size)release141();
+        return 0;
+    }
+    return "System bundle missing.";
+}
diff --git a/tools/build-141.sh b/tools/build-141.sh
new file mode 100644
index 0000000000000000000000000000000000000000..f43400fa4c8e9d31b8ff64351708aa67eae2a1bd
--- /dev/null
+++ b/tools/build-141.sh
@@ -0,0 +1,46 @@
+#!/usr/bin/env bash
+# Build a local signed NullOS ISO and release bundle.
+set -euo pipefail
+cd "$(dirname "$0")/.."
+
+serial=${1:?usage: bash tools/build-141.sh NEW_SERIAL [extra.npkg ...]}
+shift
+
+[[ $serial =~ ^[1-9][0-9]{0,9}$ ]] &&
+    ((serial >= 15 && serial <= 4294967295)) || {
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
+out="build-141-$serial"
+if [[ -e "$out" ]]; then
+    echo "Build directory already exists: $out. Choose an unused serial." >&2
+    exit 1
+fi
+for file in board-2.bin firmware-6.bin; do
+    test -s "firmware/ath10k/QCA9377/hw1.0/$file" || { echo "Missing firmware $file"; exit 1; }
+done
+mkdir "$out"
+
+export PYTHONDONTWRITEBYTECODE=1
+
+bash userspace/compat/packages.sh "$out" "$serial"
+bash userspace/ch9/build.sh "$out" "$serial"
+NULLOS_BUILD_SERIAL="$serial" bash tools/build.sh "$out" 1024
+bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-14.1.iso"
+
+python3 tools/publish10.py "$serial" "$out/NullOS-14.1.iso" \
+    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$@" | sed '/^Copy to Windows:/d; /^For HTTPS hosting/d'
+
+python3 tools/branch10.py "$out/NullPackages.bundle"
+
+python3 tools/feed141.py "$out/https"
+echo "[ OK ] ISO: $out/NullOS-14.1.iso"
+echo "[ OK ] Signed release: $out/NullPackages.bundle"
+echo "[ OK ] Local build only; nothing was published."
diff --git a/tools/feed141.py b/tools/feed141.py
new file mode 100644
index 0000000000000000000000000000000000000000..ff316b3e2f47d19f1c2a5e05978fc76aa011e958
--- /dev/null
+++ b/tools/feed141.py
@@ -0,0 +1,64 @@
+"""Assemble a signed, self-contained snapshot for main/updates/."""
+import argparse
+import os
+import re
+import struct
+import subprocess
+import tempfile
+from pathlib import Path
+import repo713 as repo
+
+def assemble(src, names=None):
+    names = names or {}
+    catalog = (src/'index.bin').read_bytes()
+    serial, rows = repo.parse(catalog)
+    repo.require('system' in rows and set(names) <= rows.keys(), 'invalid release or package override')
+    header = b'N141' + struct.pack('>I', len(catalog)) + catalog
+    items = {}
+    for name, (_, size, digest) in rows.items():
+        leaf = names.get(name, f'Null-{name}-{serial}.bundle')
+        repo.require(len(leaf)<=48 and re.fullmatch(r'Null-[a-zA-Z0-9_.-]+\.bundle',leaf)
+                     and leaf not in items, 'bad or duplicate bundle name')
+        data = bytearray((src/(name+'.bin')).read_bytes())
+        repo.require(len(data)==size and repo.sha(data)==digest, 'manifest or ISO changed')
+        chunks = list(src.glob(name+'.*.blk'))
+        for i in range(len(chunks)):
+            block = (src/f'{name}.{i}.blk').read_bytes()
+            repo.require(1<=len(block)<=32737, 'invalid block')
+            data += struct.pack('>I',len(block)) + block
+        repo.require(len(data) <= (24*1024*1024-1536 if name=='system' else 9*1024*1024),
+                     'bundle exceeds kernel limit')
+        items[leaf] = data
+        header += struct.pack('>49sI32sB',leaf.encode(),len(data),repo.sha(data),
+                              int(data.startswith(b'NPKG\0\0\0\2')))
+    sig = subprocess.check_output(['openssl','dgst','-sha256','-sign',repo.KEY],input=header)
+    repo.require(len(sig)==256 and pow(int.from_bytes(sig,'big'),65537,repo.MODULUS).to_bytes(256,'big')
+                 == b'\0\1'+b'\xff'*202+b'\0'+bytes.fromhex('3031300d060960864801650304020105000420')+repo.sha(header),
+                 'signing key mismatch')
+    index = header + sig
+    return {**{k:index+v for k,v in items.items()}, 'index':index}
+
+def write_feed(src,dest,names):
+    files = assemble(src,names)
+    repo.require(not dest.is_symlink(), 'unexpected link')
+    dest.mkdir(exist_ok=True)
+    for leaf,data in files.items():
+        f = dest/leaf
+        repo.require(not f.is_symlink() and (leaf=='index' or not f.exists() or f.read_bytes()==data),
+                     'use a unique filename per release: '+leaf)
+    old = dest/'index'
+    if old.exists() and old.read_bytes()!=files['index']:
+        prev = old.read_bytes()
+        repo.require(prev[:4]==b'N141' and prev[12:16]<files['index'][12:16], 'refusing older/conflicting index')
+    for leaf,data in files.items():  # index last
+        with tempfile.NamedTemporaryFile(dir=dest,delete=False) as f:
+            f.write(data)
+        os.replace(f.name,dest/leaf)
+        print('[ FEED ]',dest/leaf,len(data))
+
+if __name__=='__main__':
+    cli=argparse.ArgumentParser(description=__doc__)
+    cli.add_argument('source',type=Path)
+    cli.add_argument('--name',action='append',default=[],metavar='PACKAGE=Null-custom.bundle')
+    a=cli.parse_args()
+    write_feed(a.source,Path('updates'),dict(x.split('=',1) for x in a.name))
diff --git a/tools/model10.c b/tools/model10.c
index 43754c41de116037874ada486834346fa2413918..b57c2d48b813e1554ad939fb52e5430fe01f8608 100644
--- a/tools/model10.c
+++ b/tools/model10.c
@@ -127,6 +127,15 @@ bool boot_info11(Boot11 *b){(void)b;return false;}
 const char *boot_stage11(const uint8_t *p,unsigned n,pull11 pull,progress11 show,void *ctx,bool *pending){
     (void)p;(void)n;(void)pull;(void)show;(void)ctx;(void)pending;abort();
 }
+bool pmm_run11(unsigned count,uint64_t *addr){
+    *addr=(uintptr_t)malloc(4096ull*count);return *addr!=0;
+}
+static unsigned freed141;
+bool pmm_free_page(uint64_t address){
+    if(!freed141++)free((void*)(uintptr_t)address);
+    if(freed141==f141.pages)freed141=0;
+    return true;
+}
 void set_port12(int);
 int main(int argc,char **argv){
     assert(argc==2);set_port12(atoi(argv[1]));
@@ -139,6 +148,31 @@ int main(int argc,char **argv){
     assert(nsame("/apps/manual/readme","10",2) && draws>1);
     assert(exists85(HISTORY12) && exists85("/apps/gitmini") && !helper12);
     check(10,false,true,"index is current");
+    assert(exists85(CACHE141 "Null-Any_name.141.bundle"));
+    check(10,true,false,"Preview only.");
+    clearLog();readonly12=true; update10(&console,"/root",false,false); readonly12=false;
+    assert(strstr(log713,"already current"));
+    unsigned n;
+    assert(!https12_get("index-bad",bytes713,MAP141,&n));
+    assert(!feed_signature141(bytes713,n));
+    assert(!name141("null-1.bundle") && !name141("Null-../x.bundle") && !name141("Null-1.bin"));
+    assert(nullfs_read_file(INDEX713,index713,CAT_MAX,&n));
+    unsigned size=842774;
+    for(unsigned off=0;off<size;off+=65536){
+        unsigned part=size-off>65536?65536:size-off;
+        assert(fetch11(&console,10,off/65536,bytes713,part));
+        if(off)assert(bytes713[0]==10);
+    }
+    assert(exists85(CACHE141 "Null-system-10.bundle"));
+    assert(!index141());
+    assert(!load141(0));
+    f141.data[f141.len]^=1;assert(!valid141(record141(0)));release141();
+    assert(!https12_get("next-index",f141.map,MAP141,&n));
+    assert(feed_signature141(f141.map,n));
+    prune141();
+    assert(!exists85(CACHE141 "Null-system-10.bundle"));
+    assert(!exists85(CACHE141 "Null-Any_name.141.bundle"));
+    puts("PASS: 14.1 signed listing, filenames, cache, no-write repeat, ISO blocks and corruption");
     fclose(disk);
     puts("PASS: direct signed catalog, no-write login/plan, NPKG install + history, relay calls forbidden");
 }
diff --git a/tools/origin12.json b/tools/origin12.json
index 87abdb1669e76c6dce2cc804516a21f3c1ff84a9..3d36f6c5642ec4de31216a72849b053d00b4a012 100644
--- a/tools/origin12.json
+++ b/tools/origin12.json
@@ -1 +1 @@
-["https://raw.githubusercontent.com/notquota/nullOS/nullos-releases/"]
+["https://raw.githubusercontent.com/notquota/nullOS/main/updates/"]
diff --git a/tools/test-12.py b/tools/test-12.py
index 6436c4e4fa645cf661ab2ead4973d797c985c49c..9de41ee46ffea7b3c99567173323dd6ff91fe4d2 100644
--- a/tools/test-12.py
+++ b/tools/test-12.py
@@ -57,7 +57,12 @@ def suite(w,lib):
             for off in ([0,7] if name=='localhost' else [-1]):
                 run(w/'probe',str(srv.server_address[1]),str(off))
             if name=='localhost':
-                srv.artifacts={f.name.encode():f.read_bytes() for f in (w/'10/https').iterdir()}
+                import feed141
+                files=feed141.assemble(w/'10/https',{'manual':'Null-Any_name.141.bundle'})
+                srv.artifacts={k.encode():v for k,v in files.items()}
+                next_files=feed141.assemble(w/'11/https')
+                srv.artifacts[b'next-index']=next_files['index']
+                srv.artifacts[b'index-bad']=files['index'][:-1]+bytes([files['index'][-1]^1])
                 with (w/'direct.img').open('wb') as f:f.truncate(96*1024**2)
                 run(sys.executable,'tools/format-nullfs.py',w/'direct.img')
                 run('gcc','-Dcrypto_random_salt=unused_salt12','-c','kernel/security/crypto.c','-Os','-o',w/'crypto.o')
'''.encode()

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,subprocess.CalledProcessError) as error:
        sys.exit('[ FAILED ] '+str(error))

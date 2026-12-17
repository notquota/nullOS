#!/usr/bin/env python3
"""NullOS 14.4 | release 14.3 | Linux / Codespaces.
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
    need(hashlib.sha256(DIFF).hexdigest()=='b1b01445bca8fc20a79d8721cbfa50675f4dbe2b371be9918eb5fd41b1488403','Damaged installer')
    if args.show:
        sys.stdout.buffer.write(DIFF)
        return
    root=Path.cwd()
    need((root/'tools/build-143.sh').is_file(),'Run at the release 14.3 repo root.')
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
        need(18<=serial<=4294967295,'Use an unused integer release serial >=18.')
        need(not any(p.is_dir() for p in root.glob(f'build-*-{serial}')),'Build serial already used locally.')
        need((Path.home()/'.config/nullos/release713.pem').is_file(),'Local signing key unavailable.')
    with tempfile.TemporaryDirectory(prefix='nullos-144-') as stage:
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
        for test in ['test-144.py','test-143.py','test-142.py','test-11.py','test-12.py']:
            print('[ TEST ]',test,flush=True)
            subprocess.run([sys.executable,'-B','tools/'+test],check=True,cwd=stage,
                           env=dict(os.environ,PYTHONOPTIMIZE='0',PYTHONDONTWRITEBYTECODE='1'))
    if args.check:
        print('[ OK ] Tests passed. Source tree unchanged.')
        return
    if not installed:
        result=patch(root)
        need(result.returncode==0,result.stderr.decode())
    print('[ OK ] 14.4 sources installed. Undo with --undo.',flush=True)
    if args.build is not None:
        subprocess.run(['bash','tools/build-144.sh',str(args.build)],check=True)
    else:
        print('Next: bash tools/build-144.sh NEW_SERIAL')

DIFF=r'''diff --git a/kernel/drivers/wifi/ath10k/firmware.c b/kernel/drivers/wifi/ath10k/firmware.c
index d062d1046a9691215689c9222ca001d7e361bdc0..1ff961b5ba435812e5778f4a3a26cacfcf4d891c 100644
--- a/kernel/drivers/wifi/ath10k/firmware.c
+++ b/kernel/drivers/wifi/ath10k/firmware.c
@@ -14,13 +14,17 @@ __asm__(
     ".balign 4\n"
 
     "qfw_start:\n"
+#ifndef NULLOS_NO_QCA_BLOBS
     ".incbin \"" DIR "firmware-6.bin\"\n"
+#endif
     "qfw_end:\n"
 
     ".balign 4\n"
 
     "qbd_start:\n"
+#ifndef NULLOS_NO_QCA_BLOBS
     ".incbin \"" DIR "board-2.bin\"\n"
+#endif
     "qbd_end:\n"
 
     ".popsection\n"
@@ -368,6 +372,7 @@ const char *ath9377_load(
         (uintptr_t)qbd_start
     };
 
+    if(!firmware.n || !boards.n)return "Optional QCA9377 diagnostic blobs unavailable.";
     const char *error = parse(
         firmware,
         boards,
diff --git a/kernel/shell/ast.inc b/kernel/shell/ast.inc
index 0662b9565ba7f02303d70144d2c274b815ed7ff5..bbc343657f9173a4d6e1909eedd7c425cae2397e 100644
--- a/kernel/shell/ast.inc
+++ b/kernel/shell/ast.inc
@@ -21,9 +21,9 @@ static void ast_heading(struct vga_console *c,const char *title)
 struct ast_topic { const char *cmd,*usage,*description; };
 static const struct ast_topic ast_topics[] = {
     {"pci","pci","List PCI hardware devices."},
-    {"wifi","wifi [status|selftest|firmware|mmio|dma|test|host]","Identify possible PCI wireless devices."},
+    {"wifi","wifi [status|selftest|firmware|mmio|dma|test]","Identify possible PCI wireless devices."},
 
-    {"net","net [status|up|down|renew|test|reconnect|speed|stats|mmio|internet]","ip addr | ip route | ifconfig | arp -a | ping HOST"},
+    {"net","net [status|up|down|renew|test|reconnect|speed|check|stats|mmio|internet]","ip addr | ip route | ifconfig | arp -a | ping HOST"},
     {"internet","net internet","HTTP HEAD example.com | nslookup HOST | http HOST"},
     {"help", "help [COMMAND]", "List commands or show one topic."},
     {"version", "version", "Show this shell's AST release."},
@@ -36,13 +36,13 @@ static const struct ast_topic ast_topics[] = {
     {"verify","verify NAME","Verify a local NPKG against its signed catalog."},
     {"remove","remove NAME","Remove an unmodified NPKG and its receipt."},
     {"boot","boot [status|stage]","List VDI slots or retry a kernel update."},
-    {"update","update [--check|--plan|--index|--history|--rollback|--helper]","HTTPS by default. Rollback verifies a manual one-boot fallback."},
+    {"update","update [--check|--plan|--index|--history|--rollback]","Direct HTTPS. Rollback verifies a manual one-boot fallback."},
     {"deps","deps NAME","List repository revision and direct requirements."},
     {"installed","installed NAME","Read installed revision and requirements offline."},
-    {"upgrade","upgrade [NAME]","Upgrade named package or show system ISO staging details."},
+    {"upgrade","upgrade [NAME]","Upgrade a package or check the signed system release."},
     {"get","get NAME","Verify and cache a signed data package."},
     {"https","https","Verify direct HTTPS and signed index."},
-    {"sockets","net sockets | net parallel","Show active clients or test three at once."}
+    {"sockets","net sockets | net check","Show active clients or verify the signed feed."}
 };
 
 static void ast_reference(struct vga_console *c,const char *filter)
@@ -218,10 +218,6 @@ static void ast_run(struct vga_console *c,const struct shell_session *s,
 #ifndef NULLOS_77_TEST
         if(equal(rest,"--history")){history12(c,0,0);ast_boot11(c,"status");return;}
         if(equal(rest,"--rollback")){rollback12(c);return;}
-        if(equal(rest,"--helper")){
-            print_line(c,"Using legacy relay for this update only.");
-            helper12=true;update10(c,cwd,false,false);helper12=false;return;
-        }
 #endif
         if(*rest && !equal(rest,"--plan")){ast_reference(c,"update");return;}
         update10(c,cwd,*rest!=0,false);return;
@@ -237,9 +233,9 @@ static void ast_run(struct vga_console *c,const struct shell_session *s,
     if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
     if(*rest) {ast_reference(c,arg);return;}
     if(equal(arg,"version") || equal(arg,"--version")) {
-        print_line(c,"AST 3.0  |  NullOS 14.3  |  net 12  |  x86_64");
+        print_line(c,"AST 3.0  |  NullOS 14.4  |  net 12  |  x86_64");
 #if defined(NULLOS_BUILD_SERIAL) && NULLOS_BUILD_SERIAL
-        metric(c,"Kernel build: 14.3  |  release serial: ",NULLOS_BUILD_SERIAL);
+        metric(c,"Kernel build: 14.4  |  release serial: ",NULLOS_BUILD_SERIAL);
 #endif
     } else if(equal(arg,"info")) {
         ast_heading(c,"NullOS x86_64");
diff --git a/kernel/shell/boot11.inc b/kernel/shell/boot11.inc
index 3b5ff5b7bc6827caf04af2b30d284c48acf3ebf8..cffbe964a8f48ee5db04ea28ac381c8bb75383de 100644
--- a/kernel/shell/boot11.inc
+++ b/kernel/shell/boot11.inc
@@ -3,16 +3,9 @@
 static unsigned size12 __attribute__((section(".data")))=0;
 static bool fetch11(void *ctx,unsigned serial,unsigned block,uint8_t *out,unsigned want)
 {
-    if(!helper12){
-        const char *err=iso141(serial,block,out,want);
-        if(err)print_line(ctx,err);
-        return !err;
-    }
-    char q[48]="U KERNEL ";unsigned got;
-    str85(q+length(q),serial);append85(q," ");str85(q+length(q),block);append85(q,"\n");
-    if(!fetch713(ctx,q,want,&got,false) || got!=want) return false;
-    for(unsigned i=0;i<got;i++) out[i]=bytes713[4+i];
-    return true;
+    const char *err=iso141(serial,block,out,want);
+    if(err)print_line(ctx,err);
+    return !err;
 }
 static void display11(void *ctx,const char *phase,unsigned pct)
 {
diff --git a/kernel/shell/commands.c b/kernel/shell/commands.c
index 9a186a343906adcc30bf343b5163b8d2361455a6..34b8f4238bd1fa0526cea2c92b6465d116a8f9e0 100644
--- a/kernel/shell/commands.c
+++ b/kernel/shell/commands.c
@@ -1495,7 +1495,7 @@ usage:
 #include "native89.inc"
 #include "packages143.inc"
 #include "formats143.inc"
-#include "host9.inc"
+#include "git144.inc"
 
 bool commands_execute(
     struct vga_console *console,
@@ -1545,18 +1545,17 @@ bool commands_execute(
     if(equal(line,"python")){
         launch142(console,cwd,session->uid,line,argument);return true;
     }
-    if(equal(line,"git") || equal(line,"gnano")){
+    if(equal(line,"git")){
         if(session->uid) print_line(console,"Root required.");
-        else if(equal(line,"git")){
+        else{
             if(exists85("/apps/git/git")){
                 char cmd[SHELL_LINE_CAPACITY+32]="/apps/git/git ";
                 append85(cmd,argument);execute142(console,cwd,0,false,false,cmd,true);
             }else git_cmd9(console,cwd,argument);
         }
-        else gnano9(console,cwd,session,cfg,argument,input);
         return true;
     }
-    if(equal(line,"nano") || equal(line,"nulledit")){
+    if(equal(line,"nano") || equal(line,"gnano") || equal(line,"nulledit")){
         editor8(console,cwd,session,cfg,argument);
         return true;
     }
diff --git a/kernel/shell/direct12.inc b/kernel/shell/direct12.inc
index 320cba92bf60c4c8102b3cc81e1eaa0f4e9415a1..691fb473b06bd68db63370d233319375aad4a659 100644
--- a/kernel/shell/direct12.inc
+++ b/kernel/shell/direct12.inc
@@ -1,9 +1,7 @@
 #ifndef NULLOS_77_TEST
 #include "../drivers/https12.h"
 #include "../updates/feed141.inc"
-static bool helper12 __attribute__((section(".data")))=false;
-/* Map the existing signed-catalog client to release filenames. Pass only
- * legacy application requests (not update failures) to the old relay. */
+/* Resolve only release operations in the signed HTTPS feed. */
 static bool direct12(struct vga_console *c,const char *q,unsigned limit,unsigned *n,bool progress)
 {
     char leaf[65]={0};
diff --git a/kernel/shell/git144.inc b/kernel/shell/git144.inc
new file mode 100644
index 0000000000000000000000000000000000000000..9ef7b195a9b0e11d89f13c083a8cb9208c9810cb
--- /dev/null
+++ b/kernel/shell/git144.inc
@@ -0,0 +1,64 @@
+/* Read the signed release Git snapshot without contacting the VM host. */
+static void gitFetch144(struct vga_console *c,char *cwd){
+    crypto_wipe(&tx85,sizeof tx85);tx85.c=c;tx85.cwd=cwd;
+    crypto_wipe(&up10,sizeof up10);
+    if(!connect10())return;
+    unsigned n;
+    const uint8_t *row=row85(index713,tx85.indexlen,"gitrefs");
+    Info85 refs;
+    if(!row || !fetchDoc85(row,&n) || !parse85(&refs,row,bytes713+4,n) ||
+       refs.nd || refs.version!=up10.serial){
+        print_line(c,"No verified release Git snapshot. Local refs retained.");
+    }else if(plan85(c,cwd,row,tx85.indexlen,bytes713+4,n,exists85("/apps/gitrefs"))){
+        metric(c,"Fetched release snapshot ",up10.serial);
+    }
+#ifndef NULLOS_77_TEST
+    release141();f141.len=0;
+#endif
+}
+static void gitView144(struct vga_console *c,const char *leaf,bool status){
+    Info85 v;
+    tx85.c=c;
+    if(!exists85("/apps/gitrefs/.npkg")){
+        print_line(c,"No local release snapshot. Run git fetch.");return;
+    }
+    if(!local85("gitrefs",&v,true))return;
+    bool listed=false;
+    for(unsigned i=0;i<v.nf;i++)if(equal(v.files[i].name,leaf))listed=true;
+    unsigned n;
+    char path[80];
+    path85(path,"/apps/gitrefs",leaf);
+    if(!listed || !nullfs_read_file(path,bytes713,ITEM_MAX,&n)){
+        print_line(c,"Missing release snapshot file.");return;
+    }
+    if(status){
+        metric(c,"Signed release snapshot: ",v.version);
+        vga_write(c,"Release HEAD: ");
+    }
+    for(unsigned i=0;i<n;i++){
+        unsigned x=bytes713[i];
+        vga_putc(c,x=='\n'||(x>=32 && x<=126)?(char)x:'?');
+    }
+    if(!n || bytes713[n-1]!='\n')vga_putc(c,'\n');
+}
+static void git_cmd9(struct vga_console *c,char *cwd,char *arg)
+{
+    char *rest=split(arg);
+    if(equal(arg,"hash-object") && *rest){
+        const char *prefix="/apps/gitmini/hash-object --file ";
+        char line[SHELL_LINE_CAPACITY+64];
+        if(length(prefix)+length(rest)>=sizeof line){print_line(c,"Path too long.");return;}
+        copy_string(line,prefix);copy_string(line+length(prefix),rest);
+        command89(c,cwd,0,false,true,line);return;
+    }
+    if(equal(arg,"rev-parse") && equal(rest,"HEAD")){gitView144(c,"HEAD",false);return;}
+    if(!*rest){
+        if(equal(arg,"fetch")){gitFetch144(c,cwd);return;}
+        if(equal(arg,"status")){gitView144(c,"HEAD",true);return;}
+        if(equal(arg,"log")){gitView144(c,"log",false);return;}
+        if(equal(arg,"ls-files")){gitView144(c,"files",false);return;}
+        if(equal(arg,"--version")){print_line(c,"NullOS release Git viewer 14.4");return;}
+    }
+    print_line(c,"Local: git hash-object PATH");
+    print_line(c,"Release snapshot: git status | fetch | log | rev-parse HEAD | ls-files");
+}
diff --git a/kernel/shell/help.c b/kernel/shell/help.c
index 28aee5652871f3acba944796eef6d3051c5ccb05..c24241a339040d091bd134f84006fe321dd8454d 100644
--- a/kernel/shell/help.c
+++ b/kernel/shell/help.c
@@ -10,6 +10,7 @@ struct help_entry {
 static const struct help_entry entries[] = {
     {"AST","ast","ast help [COMMAND]","Display the AST system command reference."},
     {"AST","ast","ast info | status | version","Display host information or live statistics."},
+    {"AST","ast","ast net status | reconnect | check","Check eth0, DHCP and direct signed HTTPS."},
     {"AST","ast","ast drivers [list|status]","List built-ins and available checks."},
     {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
     {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
@@ -24,8 +25,8 @@ static const struct help_entry entries[] = {
     {"Processes","program","NAME [ARGS]","Run /bin or a unique signed package executable as root."},
     {"Processes","lx","lx APP --out /root/NEW","Save a new file after successful exit."},
     {"Processes","lx","lx APP --tty","Allow terminal input and ANSI colors for 30s."},
-    {"Tools","git","git help","Git release history and local blob hashes."},
-    {"Text","gnano","gnano /root/NAME","Share one text file with paired host GNU nano."},
+    {"Tools","git","git help","Read signed release metadata and hash local files."},
+    {"Text","gnano","gnano /root/NAME","Edit locally in NullEdit. ^O save, ^X exit."},
     {"Processes","lxinfo","lxinfo APP","Check a packaged Linux static PIE."},
     {"Processes","lx","lx APP [--file PATH]","Run via NullCompat with optional read-only input."},
     {"Processes","elfinfo","elfinfo APP","Check static or native PIE imports without running."},
diff --git a/kernel/shell/history12.inc b/kernel/shell/history12.inc
index df9c4da144477f4e41ea00699dc60929a524b5c7..c95c09114a89ed26b6c998ab79babad94acd460d 100644
--- a/kernel/shell/history12.inc
+++ b/kernel/shell/history12.inc
@@ -16,7 +16,7 @@ static void history12(struct vga_console *c,unsigned serial,const char *result)
         return;
     }
     char entry[96]="Release ";
-    str85(entry+length(entry),serial);append85(entry,helper12?" (relay) ":" (HTTPS) ");
+    str85(entry+length(entry),serial);append85(entry," (HTTPS) ");
     append85(entry,result);append85(entry,"\n");
     unsigned skip=0,len=length(entry);
     while(n-skip+len>sizeof data){
diff --git a/kernel/shell/host9.inc b/kernel/shell/host9.inc
deleted file mode 100644
index bec916f8d247509683ebce4960eab5bbc6809570..0000000000000000000000000000000000000000
--- a/kernel/shell/host9.inc
+++ /dev/null
@@ -1,99 +0,0 @@
-/* Restrict the relay to fixed verbs. Never evaluate input as a host command. */
-static void git_cmd9(struct vga_console *c,char *cwd,char *arg)
-{
-    char *rest=split(arg);
-    if(equal(arg,"hash-object") && *rest){
-        const char *prefix="/apps/gitmini/hash-object --file ";
-        char line[SHELL_LINE_CAPACITY+64];
-        if(length(prefix)+length(rest)>=sizeof line){print_line(c,"Path too long.");return;}
-        copy_string(line,prefix);copy_string(line+length(prefix),rest);
-        command89(c,cwd,0,false,true,line);return;
-    }
-    const char *q=0;
-    if(equal(arg,"rev-parse") && equal(rest,"HEAD")) q="G HEAD\n";
-    if(!*rest){
-        if(equal(arg,"log")) q="G LOG\n";
-        if(equal(arg,"ls-files")) q="G FILES\n";
-        if(equal(arg,"fetch")) q="G FETCH\n";
-        if(equal(arg,"status")) q="G STATUS\n";
-        if(equal(arg,"--version")) q="G VERSION\n";
-    }
-    if(!q){
-        print_line(c,"Local: git hash-object PATH (install gitmini first)");
-        print_line(c,"Host release: git status | log | fetch | rev-parse HEAD | ls-files");
-        return;
-    }
-    unsigned n;
-    if(!fetch713(c,q,1800,&n,false)) return;
-    for(unsigned i=0;i<n;i++){
-        unsigned char ch=bytes713[4+i];
-        vga_putc(c,ch=='\n'||(ch>=32 && ch<=126)?ch:'?');
-    }
-    if(n && bytes713[3+n]!='\n') vga_putc(c,'\n');
-}
-
-static bool editor_rpc9(struct vga_console *c,const char *code,const char *action,unsigned *n)
-{
-    char line[480];
-    if(length(action)>440) return false;
-    copy_string(line,"N ");copy_string(line+2,code);
-    line[18]=' ';copy_string(line+19,action);copy_string(line+length(line),"\n");
-    bool ok=fetch713(c,line,8193,n,false);
-    crypto_wipe(line,sizeof line);return ok;
-}
-static bool nano_ack9(struct vga_console *c,const char *code,const char *action)
-{
-    unsigned n;
-    return editor_rpc9(c,code,action,&n) && n==2 && bytes713[4]=='O' && bytes713[5]=='K';
-}
-static void gnano9(struct vga_console *c,const char *cwd,const struct shell_session *s,
-                   struct system_config *cfg,const char *arg,shell_input_fn input)
-{
-    char code[18]={0},line[404]={0};
-    crypto_wipe(&ed,sizeof ed);
-    if(!*arg || !resolve_path(cwd,arg,ed.path) || !leaf9(ed.path) ||
-       !e_open(s,cfg) || ed.len>8192){
-        print_line(c,"gnano: use a non-private /root/NAME, ASCII text up to 8 KiB.");goto end;
-    }
-    print_line(c,"Sends text to the local VM host. Do not send secrets.");
-    vga_write(c,"One-time host code (blank cancels): ");
-    if(!input || !input(c,code,sizeof code,true) || length(code)!=16) goto end;
-    for(unsigned i=0;i<16;i++)
-        if(!((code[i]>='0' && code[i]<='9') || (code[i]>='a' && code[i]<='f'))) goto end;
-    if(!nano_ack9(c,code,"START")) goto end;
-    const char *hex="0123456789abcdef";
-    for(unsigned off=0;off<ed.len;){
-        unsigned j=2;line[0]='D';line[1]=' ';
-        while(j<402 && off<ed.len){
-            unsigned v=(unsigned char)ed.buf[off++];
-            line[j++]=hex[v>>4];line[j++]=hex[v&15];
-        }
-        line[j]=0;
-        if(!nano_ack9(c,code,line)) goto end;
-    }
-    if(!nano_ack9(c,code,"EDIT")) goto end;
-    print_line(c,"Approve on the host, save and exit GNU nano. Return here and press Enter.");
-    for(;;){
-        char key=editor_read_key();if(!key || key==27 || key==KEY_CANCEL) goto end;
-        if(key!='\n') continue;
-        unsigned n;
-        if(!editor_rpc9(c,code,"READ",&n)) goto end;
-        if(n==4 && bytes713[4]=='W'){print_line(c,"Host still editing. Press Enter after closing.");continue;}
-        if(!n || bytes713[4]!='='){print_line(c,"Edit cancelled.");goto end;}
-        for(unsigned i=1;i<n;i++){
-            uint8_t k=bytes713[4+i];if(k!='\n' && k!='\t' && (k<32 || k>126)) goto end;
-        }
-        ed.pos=0;
-        if(!e_change(ed.len,(const char *)bytes713+5,n-1)) goto end;
-        ed.pos=0;ed.msg="Review edit. ^O save, ^X exit, ^Z undo.";
-        vga_live(c);
-        for(;;){
-            e_draw(c);key=editor_read_key();
-            if(!key || !e_key(key,s,cfg)) break;
-        }
-        vga_overlay(c,0,0,0);break;
-    }
-end:
-    crypto_wipe(&ed,sizeof ed);crypto_wipe(code,sizeof code);
-    crypto_wipe(line,sizeof line);crypto_wipe(bytes713,8197);
-}
diff --git a/kernel/shell/net.inc b/kernel/shell/net.inc
index 4968788945681799dffff2c23b6d98ddc21684ed..2dfb500d96f6cc042138481f8b481001f36d2497 100644
--- a/kernel/shell/net.inc
+++ b/kernel/shell/net.inc
@@ -506,7 +506,7 @@ static void qca_visit(
     );
 }
 
-#include "wifi.inc"
+#include "../drivers/wifi/ath10k/bmi.h"
 extern unsigned bmi_check(void);
 static void net_cmd(
     struct vga_console *c,
@@ -520,11 +520,8 @@ static void net_cmd(
         return;
     }
 
-    if(equal(arg,"wifi") && (equal(rest,"test") ||
-       (rest[0]=='h' && rest[1]=='o' && rest[2]=='s' && rest[3]=='t' &&
-        (!rest[4] || rest[4]==' ')))) {
+    if(equal(arg,"wifi") && equal(rest,"test")){
         if(uid){print_line(c,"Root required.");return;}
-        if(rest[0]=='h'){wifi_host(c,split(rest));return;}
         net_cmd(c,uid,"wifi","status");
         net_cmd(c,uid,"wifi","firmware");
         CeStats st;
@@ -767,6 +764,8 @@ static void net_cmd(
         };
 
         pci_walk(qca_visit, &scan);
+        print_line(c,"Radio diagnostics only. VirtualBox uses eth0, including over Wi-Fi.");
+        net_status(c);
 
         if (!scan.count)
             print_line(
diff --git a/kernel/shell/repo.inc b/kernel/shell/repo.inc
index 7a87f527ed24762c0239d3e32b5df896f1a116c0..af3c983bb6a8b8e1c61dbf303cb4aa22f7da086e 100644
--- a/kernel/shell/repo.inc
+++ b/kernel/shell/repo.inc
@@ -1,9 +1,6 @@
-/* The VirtualBox relay is a transport, not the signing authority.
- * No commands from the relay or package payload are ever executed. */
+/* Only direct HTTPS in the bootable kernel. */
 #include "../security/release.h"
 #define INDEX713 "/var/lib/ast-index"
-#define HOST713 0x0a000202u
-#define PORT713 4713
 static uint8_t index713[CAT_MAX] __attribute__((section(".data")))={0};
 static uint8_t bytes713[ITEM_MAX+4] __attribute__((section(".data")))={0};
 
@@ -16,69 +13,14 @@ static bool fail713(struct vga_console *c,const char *why)
 static bool fetch713(struct vga_console *c,const char *request,unsigned limit,
                      unsigned *size,bool progress)
 {
-#ifndef NULLOS_77_TEST
-    if(!helper12 && (equal(request,"INDEX\n") || request[0]=='B' ||
-       (request[0]=='G' && request[1]=='E' && request[2]=='T' && request[3]==' ')))
-        return direct12(c,request,limit,size,progress);
-#endif
-    if(socket_count()) return fail713(c,"TCP clients busy.");
-    const char *err=socket_start(0,HOST713,PORT713,(const uint8_t *)request,
-                                  length(request),bytes713,limit+4);
-    if(err) return fail713(c,err);
-    unsigned received=0,next=25;
-    if(progress) print_line(c,"Download: 0%");
-    for(;;){
-        socket_pump();
-        bool done=socket_done(0,&received,&err);
-        if(received>=4 && progress){
-            unsigned total=be713(bytes713);
-            if(!total || total>limit){err="Relay refused request or invalid length.";break;}
-            while(next<100 && (received-4)*100>=total*next){
-                number(c,next);print_line(c,"%");next+=25;
-            }
-        }
-        if(done) break;
-#ifndef NULLOS_77_TEST
-        __asm__ volatile("hlt" ::: "memory");
-#endif
-    }
-    socket_close(0);
-    if(err) return fail713(c,err);
-    if(received<=4 || received-4!=be713(bytes713))
-        return fail713(c,"Relay denied request or incomplete response. Check host log.");
-    *size=received-4;
-    return true;
-}
-static void parallel713(struct vga_console *c)
-{
-    if(socket_count()){fail713(c,"TCP clients busy.");return;}
-    uint8_t buf[INET_CLIENTS][8];
-    unsigned open=0;
-    const char *why=0;
-    for(;open<INET_CLIENTS;open++){
-        why=socket_start(open,HOST713,PORT713,(const uint8_t *)"PING\n",5,buf[open],8);
-        if(why) break;
-    }
-    while(!why){
-        socket_pump();
-        unsigned done=0;
-        for(unsigned i=0;i<open;i++){
-            unsigned n;
-            if(!socket_done(i,&n,&why)) continue;
-            if(why) break;
-            if(n!=8 || be713(buf[i])!=4 || be713(buf[i]+4)!=0x504f4e47){
-                why="Invalid relay reply.";break;
-            }
-            ++done;
-        }
-        if(why || done==open) break;
-#ifndef NULLOS_77_TEST
-        __asm__ volatile("hlt" ::: "memory");
+#ifdef NULLOS_77_TEST
+    /* Legacy transaction tests supply a local, disk-backed fixture. */
+    extern bool fixture144(const char *,uint8_t *,unsigned,unsigned *);
+    (void)progress;
+    return fixture144(request,bytes713,limit,size) || fail713(c,"Fixture read failed.");
+#else
+    return direct12(c,request,limit,size,progress);
 #endif
-    }
-    while(open) socket_close(--open);
-    if(why) fail713(c,why);
-    else print_line(c,"3/3 TCP clients received PONG.");
 }
 static bool store713(struct vga_console *c,const char *path,const void *data,unsigned size)
 {
@@ -136,10 +78,7 @@ static void package713(struct vga_console *c,const char *name,bool install,bool
         vga_write(c,item);vga_write(c,"  v");number(c,be713(row+24));
         metric(c,"  index object bytes: ",be713(row+28));
         if(iso){
-            print_line(c,"Verified catalog entry. Host staging arguments:");
-            vga_write(c,"stage ");number(c,be713(index713+4));vga_putc(c,' ');
-            for(unsigned j=0;j<32;j++) net_hex(c,row[32+j],2);
-            print_line(c,"\nUse the same source on the host. No disk changed by staging.");
+            print_line(c,"Verified system ISO. Run ast update --plan, then ast update on a VDI.");
             return;
         }
         if(search) continue;
@@ -202,18 +141,17 @@ static bool repo713(struct vga_console *c,unsigned uid,char *cmd,char *args)
         args=split(args);
     }else if(net){
         if(equal(args,"sockets")){metric(c,"TCP clients in use (max 3): ",socket_count());return true;}
-        if(!equal(args,"parallel")) return false;
+        if(!equal(args,"check") && !equal(args,"parallel")) return false;
     }else if(!equal(cmd,"update") && !equal(cmd,"upgrade") &&
              !equal(cmd,"get") && !equal(cmd,"https")) return false;
     if(uid){fail713(c,"Root required.");return true;}
     unsigned n;
-    if(net) parallel713(c);
-    else if(pkg || equal(cmd,"get")) package713(c,args,install,search,false);
-    else if(*args) fail713(c,"Unexpected arguments.");
+    if(pkg || equal(cmd,"get")) package713(c,args,install,search,false);
+    else if(*args && !net) fail713(c,"Unexpected arguments.");
     else if(equal(cmd,"update")) (void)catalog713(c,&n,true);
     else if(equal(cmd,"upgrade")) package713(c,"system",false,false,true);
 #ifndef NULLOS_77_TEST
-    else if(equal(cmd,"https")){
+    else if(net || equal(cmd,"https")){
         if(fetch713(c,"INDEX\n",CAT_MAX,&n,false)){
             if(catalog_ok(bytes713+4,n)){
                 print_line(c,"TLS 1.2, hostname and catalog signature verified.");
@@ -222,10 +160,5 @@ static bool repo713(struct vga_console *c,unsigned uid,char *cmd,char *args)
         }
     }
 #endif
-    else if(fetch713(c,"TLS\n",3,&n,false)){
-        if(n==3 && crypto_equal(bytes713+4,(const uint8_t *)"TLS",3))
-            print_line(c,"Host reports TLS certificate and hostname verified.");
-        else fail713(c,"Invalid relay response.");
-    }
     return true;
 }
diff --git a/kernel/shell/update10.inc b/kernel/shell/update10.inc
index e99e49f634a44d0ec8e346543b97f2543e82e2c5..e5c8110673d505e704f28c2154ea808bafb107d0 100644
--- a/kernel/shell/update10.inc
+++ b/kernel/shell/update10.inc
@@ -18,6 +18,7 @@ static void tag10(struct vga_console *c,bool ok,const char *msg)
 #endif
 #include "history12.inc"
 #include "boot11.inc"
+#ifdef NULLOS_77_TEST
 static bool rpc10(const char *op,uint8_t *code)
 {
     char q[40]="U ";unsigned n;
@@ -29,6 +30,7 @@ static bool rpc10(const char *op,uint8_t *code)
     if(!fetch713(tx85.c,q,1,&n,false) || n!=1) return false;
     *code=bytes713[4];return true;
 }
+#endif
 #define TEMP10 "/var/lib/.ast-next"
 #define BACK10 "/var/lib/.ast-last"
 static bool connect10(void)
@@ -36,12 +38,10 @@ static bool connect10(void)
     struct vga_console *c=tx85.c;
     if(exists85(TEMP10) || exists85(BACK10))
         return bad85("Index recovery needed: inspect /var/lib/.ast-next and .ast-last.");
-    unsigned n;uint8_t code;
-#ifndef NULLOS_77_TEST
-    if(helper12)
-#endif
-    {
-    if(!fetch713(c,"U SOURCE\n",160,&n,false)) return bad85("Start the Chapter 10 release helper.");
+    unsigned n;
+#ifdef NULLOS_77_TEST
+    uint8_t code;
+    if(!fetch713(c,"U SOURCE\n",160,&n,false)) return bad85("Missing simulated source.");
     for(unsigned i=0;i<n;i++){
         uint8_t ch=bytes713[4+i];
         up10.source[i]=ch>=32 && ch<=126 && ch!=39?(char)ch:'?';
@@ -51,20 +51,14 @@ static bool connect10(void)
     if(!rpc10("START",&code)) return false;
     for(unsigned i=0;code=='W';i++){
         if(i>=(up10.login?15u:600u)) return bad85("Refresh pending. Retry ast update later.");
-#ifndef NULLOS_77_TEST
-        uint64_t start=timer_ticks();
-        while(timer_ticks()-start<10){net_poll();__asm__ volatile("hlt" ::: "memory");}
-#endif
         if(!rpc10("STATE",&code)) return false;
     }
     if(code!='R') return bad85("Fetch failed. Keeping the previous release.");
-    }
+#endif
     if(!fetch713(c,"INDEX\n",CAT_MAX,&n,false)) return false;
 #ifndef NULLOS_77_TEST
-    if(!helper12){
-        copy_string(up10.source,origin12());
-        vga_write(c,"HTTPS: ");print_line(c,up10.source);
-    }
+    copy_string(up10.source,origin12());
+    vga_write(c,"HTTPS: ");print_line(c,up10.source);
 #endif
     const uint8_t *p=bytes713+4;
     if(!catalog_ok(p,n)) return bad85("Catalog signature rejected.");
@@ -101,7 +95,7 @@ static bool plan10(void)
             if(equal(name,"system")) continue;
 #ifndef NULLOS_77_TEST
             /* Raw files remain available to explicit package commands. */
-            if(!helper12 && !record141((at-8)/64)[85]){other++;continue;}
+            if(!record141((at-8)/64)[85]){other++;continue;}
 #endif
             bool seen=false;
             for(unsigned i=0;i<tx85.count;i++) if(equal(name,tx85.nodes[i].now.name)) seen=true;
@@ -133,16 +127,18 @@ static bool plan10(void)
 #ifndef NULLOS_77_TEST
         if(boot_vdi11()){
             up10.mode='V';
-        }else if(!helper12){
+        }else{
+            up10.mode='O';
             print_line(c,"Optical boot: package updates only. Boot the VDI for kernel staging.");
-        }else
-#endif
+        }
+#else
         {
         uint8_t code;
         if(!rpc10("CHECK",&code)) return false;
         if(code!='S' && code!='P' && code!='C') return bad85("Host ISO plan mismatch.");
         up10.mode=code;
         }
+#endif
     }
     metric(c,"Release: ",up10.serial);
     if(other) metric(c,"Legacy or raw items left unmanaged: ",other);
@@ -162,7 +158,9 @@ static bool plan10(void)
     }
     if(up10.refresh) print_line(c,"  INDEX   " INDEX713);
     if(up10.mode=='V') print_line(c,"  CHECK   system.bin -> inactive VDI slot if changed");
+#ifdef NULLOS_77_TEST
     if(up10.mode=='P') print_line(c,"  STAGE   system.bin -> NullOS-staged/ (host ISO)");
+#endif
     return true;
 }
 static void draw10(void)
@@ -179,12 +177,16 @@ static void draw10(void)
     if(up10.total){
         str85(pull+length(pull),up10.pct);append85(pull,"%");
     }else append85(pull,"no payload");
-    if(up10.mode=='P'){
+    if(up10.mode=='V') copy_string(image,"VDI - kernel check after package commit");
+    else if(up10.mode=='O') copy_string(image,"Optical boot - packages only");
+#ifdef NULLOS_77_TEST
+    else if(up10.mode=='P'){
         copy_string(image,"Updating ISO (host staging) - ");
         str85(image+length(image),up10.iso);append85(image,"% done");
-    }else if(up10.mode=='V') copy_string(image,"VDI - kernel check after package commit");
+    }
     else if(up10.mode=='C') copy_string(image,"ISO - unchanged on host");
     else if(up10.mode=='S') copy_string(image,"ISO - already staged on host");
+#endif
     else copy_string(image,up10.login?"ISO - not part of login":"ISO - not in catalog");
     vga_progress10(tx85.c,pull,image);
 }
@@ -198,11 +200,13 @@ static bool advance10(unsigned bytes)
     if(bytes>up10.total-up10.received) return false;
     up10.received+=bytes;
     if(up10.total) up10.pct=(unsigned)((uint64_t)up10.received*100/up10.total);
+#ifdef NULLOS_77_TEST
     if(up10.mode=='P' && up10.iso<100){
         uint8_t p;
         if(!rpc10("ISO",&p) || p>100 || p<old) return false;
         up10.iso=p;
     }
+#endif
     if(up10.pct!=last || up10.iso!=old) draw10();
     return true;
 }
@@ -242,8 +246,10 @@ static bool apply10(void)
     for(unsigned i=0;i<tx85.used;i++)
         if(!stage85(&tx85.nodes[tx85.order[i]])) goto abort;
     if(up10.received!=up10.total) goto abort;
+#ifdef NULLOS_77_TEST
     for(unsigned i=0;up10.mode=='P' && up10.iso<100;i++)
         if(i>=520 || !advance10(0)) goto abort;
+#endif
     finish10();
     unsigned n;
     if(!fetch713(c,"INDEX\n",CAT_MAX,&n,false) || n!=tx85.indexlen ||
@@ -272,18 +278,22 @@ static bool apply10(void)
         append85(msg,x->now.name);append85(msg," v");str85(msg+length(msg),x->now.version);
         tag10(c,true,msg);
     }
+#ifdef NULLOS_77_TEST
     if(up10.mode=='P') tag10(c,true,"ISO verified and staged on host. Running image unchanged.");
     if(up10.mode=='S') tag10(c,true,"Host ISO already staged.");
     if(up10.mode=='C') tag10(c,true,"Host ISO unchanged.");
+#endif
     if(!clean) print_line(c,"[ WARN ] Update live. Previous staging files need cleanup.");
     metric(c,"Application files written: ",up10.files);
     return true;
 abort:
     finish10();
+#ifdef NULLOS_77_TEST
     if(up10.mode=='P'){
         if(up10.iso!=100){uint8_t code;(void)rpc10("CANCEL",&code);}
         else print_line(c,"[ WARN ] The verified host ISO remains staged; it was not activated.");
     }
+#endif
     return undo85();
 }
 static void update10(struct vga_console *c,const char *cwd,bool preview,bool login)
@@ -307,7 +317,7 @@ static void update10(struct vga_console *c,const char *cwd,bool preview,bool log
     }
 #ifndef NULLOS_77_TEST
     f141.preview=preview;
-    if(ok && !preview && !helper12 && up10.refresh)prune141();
+    if(ok && !preview && up10.refresh)prune141();
 #endif
     ok=ok && plan10() && (preview || apply10());
 #ifndef NULLOS_77_TEST
@@ -319,7 +329,7 @@ static void update10(struct vga_console *c,const char *cwd,bool preview,bool log
 #ifndef NULLOS_77_TEST
     else if(up10.mode=='V'){
         Boot11 b;
-        if(!helper12 && !tx85.used && !up10.refresh && boot_info11(&b) &&
+        if(!tx85.used && !up10.refresh && boot_info11(&b) &&
            b.revision[b.running]==up10.serial) return;
         stage11(c,true);
     }
diff --git a/kernel/shell/wifi.inc b/kernel/shell/wifi.inc
deleted file mode 100644
index 8bdad5788c7506f4d244a9151a1061e8e3562b51..0000000000000000000000000000000000000000
--- a/kernel/shell/wifi.inc
+++ /dev/null
@@ -1,66 +0,0 @@
-#include "../arch/x86_64/io.h"
-#include "../drivers/ipv4.h"
-#include "../drivers/wifi/ath10k/bmi.h"
-
-static void wifi_host(struct vga_console *c,char *arg)
-{
-    char *val=split(arg);
-    char op=equal(arg,"status")?'S':equal(arg,"scan")?'L':
-            equal(arg,"saved")?'P':equal(arg,"connect")?'C':
-            equal(arg,"disconnect")?'D':equal(arg,"forget")?'F':0;
-    unsigned id=0;
-    bool needs=op=='C'||op=='F';
-    if(needs) {
-        while(*val>='0' && *val<='9' && id<100) id=id*10+(*val++-'0');
-    }
-    if(!op || *val || (needs && (!id || id>99))) {
-        print_line(c,"ast wifi host status|scan|saved|connect N|disconnect|forget N");
-        return;
-    }
-    enum { U=0x3f8 };
-    if(inb(U+5)==255){print_line(c,"COM1 unavailable.");return;}
-    outb(U+3,3);outb(U+1,0);outb(U+3,128);
-    outb(U,12);outb(U+1,0);outb(U+3,3);
-    outb(U+2,7);outb(U+4,3);
-    static uint32_t seq __attribute__((section(".data")))=0;
-    char req[13]="W00000000S00\n";
-    uint32_t tag=++seq;
-    for(unsigned i=0;i<8;i++)
-        req[8-i]="0123456789abcdef"[(tag>>(4*i))&15];
-    req[9]=op;req[10]='0'+id/10;req[11]='0'+id%10;
-    print_line(c,"Windows Wi-Fi / COM1");
-    if(needs || op=='D') print_line(c,"Approve in the Windows helper within 25s.");
-    uint64_t start=timer_ticks(),last=start;
-    for(unsigned i=0;i<sizeof req;i++){
-        while(!(inb(U+5)&32)){
-            if(timer_ticks()-start>100){print_line(c,"COM1 TX timeout.");return;}
-        }
-        outb(U,req[i]);
-    }
-    static char buf[4096] __attribute__((section(".data")))={0};
-    unsigned n=0;
-    uint64_t limit=(needs || op=='D')?3600:1200;
-    while(timer_ticks()-start<limit){
-        uint8_t state=inb(U+5);
-        if(state&30){print_line(c,"COM1 receive error. Retry.");return;}
-        if(!(state&1)){
-            if(timer_ticks()!=last){last=timer_ticks();net_poll();}
-            __asm__ volatile("pause");
-            continue;
-        }
-        uint8_t x=inb(U);
-        if(n>=sizeof buf || (x!='\n' && (x<32 || x>126))){
-            print_line(c,"Invalid host reply.");return;
-        }
-        buf[n++]=(char)x;
-        if(n>=13 && x=='\n' && buf[n-2]=='.' && buf[n-3]=='\n'){
-            bool ok=buf[9]=='\n';
-            for(unsigned i=0;i<9;i++) if(buf[i]!=req[i]) ok=false;
-            buf[n-2]=0;
-            if(ok) vga_write(c,buf+10);
-            else print_line(c,"Stale reply. Check host status.");
-            return;
-        }
-    }
-    print_line(c,"Host timeout. Check Windows before retrying.");
-}
diff --git a/tools/RELEASE-14.4.md b/tools/RELEASE-14.4.md
new file mode 100644
index 0000000000000000000000000000000000000000..6f37da6387e68cf1c253ec6c082d9b06fe5663ef
--- /dev/null
+++ b/tools/RELEASE-14.4.md
@@ -0,0 +1,70 @@
+# NullOS 14.4
+
+## Build and install
+
+In the 14.3 checkout in Codespaces, keep the existing local signing key.
+Choose an unused release serial greater than the one in updates/index.
+For a 14.3 installation on serial 17, use the following commands.
+
+    python3 nullos-14.4.py --check
+    python3 nullos-14.4.py --build 18
+
+The second command includes all tests. For future builds use bash
+tools/build-144.sh NEW_SERIAL. The default build still needs ntfs-3g on
+Linux to create the NTFS template. QCA9377 firmware is optional for
+Ethernet builds. The builder generates build-144-18/NullOS-14.4.iso and
+updates/index plus the matching Null-*.bundle files. Publish the whole
+new feed together on main. No source commit or push is automated.
+
+The new release builder produces data directly, with no NullRepo script,
+Git bundle server or Windows staging directory. Historical build tools
+and isolated regression tests remain in the tree. The tests can print
+messages about simulated host staging in temporary files.
+
+## VirtualBox
+
+Use the existing A/B VDI. Back it up before testing. Use adapter 1 with
+NAT, Intel PRO/1000 MT Desktop (82540EM), and Cable Connected. Disable
+the old Wi-Fi COM1 named pipe in VM settings if it points to a helper.
+No serial endpoint, port forwarding or Windows Python process is needed.
+NullOS sees eth0 even if the host is using Wi-Fi. The guest cannot select
+host SSIDs. Physical QCA9377 support remains diagnostic only.
+
+After publishing, these commands run as administrator on 14.3.
+
+    ast net status
+    ast https
+    ast update --plan
+    ast update
+
+If no address is assigned, try ast net reconnect. The guest checks
+certificates and signatures, caches verified bundles in /kernel/updates,
+stages the kernel in the inactive slot and requests reboot after successful
+verification and flush. An ISO boot supports package updates only. If
+staging fails, inspect ast boot status and retry ast boot stage. Manual
+staging still requires manual reboot.
+
+## After boot
+
+    ast version
+    ast boot status
+    ast net check
+    git status
+    git fetch
+    git log
+    git ls-files
+    git rev-parse HEAD
+    gnano /root/example.txt
+
+The direct HTTPS check also accepts the former ast net parallel alias.
+There is no fallback to a host server. An invalid listing stops the update.
+gnano and nano use the guest NullEdit editor. Ctrl+O saves and Ctrl+X exits.
+No file contents are sent to the host editor.
+
+The built-in Git commands show a signed snapshot of the release payload
+files. The snapshot identifies a temporary Git commit made from those files
+before adding gitrefs and the signed index. It is independent of the source
+checkout and contains one release commit. git fetch refreshes only the
+gitrefs package using direct HTTPS. The installed snapshot works offline.
+git hash-object still runs the local gitmini executable. The viewer does
+not implement arbitrary remote clones, pushes or working-tree operations.
diff --git a/tools/build-144.sh b/tools/build-144.sh
new file mode 100644
index 0000000000000000000000000000000000000000..881b6d1fca289e845bdee1e557ffed3f764a7f13
--- /dev/null
+++ b/tools/build-144.sh
@@ -0,0 +1,45 @@
+#!/usr/bin/env bash
+# Build a local signed NullOS ISO and release bundle.
+set -euo pipefail
+cd "$(dirname "$0")/.."
+
+serial=${1:?usage: bash tools/build-144.sh NEW_SERIAL [extra.npkg ...]}
+shift
+
+[[ $serial =~ ^[1-9][0-9]{0,9}$ ]] &&
+    ((serial >= 18 && serial <= 4294967295)) || {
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
+out="build-144-$serial"
+if [[ -e "$out" ]]; then
+    echo "Build directory already exists: $out. Choose an unused serial." >&2
+    exit 1
+fi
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
+bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-14.4.iso"
+
+python3 tools/publish144.py "$serial" "$out/NullOS-14.4.iso" \
+    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$out/npy.npkg" "$out/pkgstore.npkg" "$out/formats.npkg" "$@"
+
+python3 tools/feed141.py "$out/https"
+echo "[ OK ] ISO: $out/NullOS-14.4.iso"
+echo "[ OK ] Signed feed: updates/index and matching Null-*.bundle files"
+echo "[ OK ] Local build only; nothing was published."
diff --git a/tools/build.sh b/tools/build.sh
index 506d4589669bb5c5fa4a52ac067ad6008b8703e1..7810bfd0ef379dfcc26541b3ff71e22368f9f3c5 100644
--- a/tools/build.sh
+++ b/tools/build.sh
@@ -73,6 +73,13 @@ objects=("$work/hello_blob.o" "$work/nread.blob.o" "$work/libnull.so.blob.o")
 echo "[ BUILD ] Pinned BearSSL and X.509 trust roots"
 python3 -B tools/tls12.py "$work"
 python3 -B tools/roots12.py "$work"
+# The virtual NIC does not depend on optional physical WLAN diagnostics.
+qca=firmware/ath10k/QCA9377/hw1.0
+radio=()
+if [[ ! -s "$qca/firmware-6.bin" || ! -s "$qca/board-2.bin" ]]; then
+    radio=(-DNULLOS_NO_QCA_BLOBS)
+    echo "[ BUILD ] Ethernet enabled, optional QCA diagnostic blobs absent."
+fi
 # Compile all kernel C and assembly sources.
 
 while IFS= read -r -d '' src; do
@@ -83,7 +90,7 @@ while IFS= read -r -d '' src; do
 
     gcc \
         -I"$work/inc" -I"$work" \
-        "-DNULLOS_BUILD_SERIAL=${serial}u" \
+        "${radio[@]}" "-DNULLOS_BUILD_SERIAL=${serial}u" \
         -std=c11 \
         -m64 \
         -Os \
diff --git a/tools/model10.c b/tools/model10.c
index 2892d54d3febe925035b81ea521df33685492d3e..e4cefcf44491efbdc458085828abf78c00daa6c8 100644
--- a/tools/model10.c
+++ b/tools/model10.c
@@ -45,7 +45,7 @@ const char *socket_start(unsigned slot,IP ip,uint16_t port,const uint8_t *q,
 #ifdef DIRECT12
     abort(); /* No relay allowed during the HTTPS integration test. */
 #endif
-    assert(!busy && !slot && ip==HOST713 && port==PORT713);
+    assert(!busy && !slot && ip==0 && port==0);
     extern unsigned current,raw85,rle85;
     assert(n && n<60 && q[n-1]=='\n');
     busy=1;
@@ -72,6 +72,17 @@ const char *socket_start(unsigned slot,IP ip,uint16_t port,const uint8_t *q,
     }
     return 0;
 }
+#ifdef NULLOS_77_TEST
+bool fixture144(const char *request,uint8_t *buf,unsigned limit,unsigned *size){
+    unsigned got;
+    const char *err=socket_start(0,0,0,(const uint8_t*)request,length(request),buf,limit+4);
+    if(err)return false;
+    bool ok=socket_done(0,&got,&err) && !err && got>=5 && got-4==be713(buf);
+    socket_close(0);
+    if(ok)*size=got-4;
+    return ok;
+}
+#endif
 unsigned current=8,raw85,rle85;
 static void clearLog(void){pos=0;log713[0]=0;}
 static struct vga_console console;
@@ -159,7 +170,20 @@ int main(int argc,char **argv){
     assert(!exists85(INDEX713) && !exists85("/apps/manual"));
     check(10,false,false,"Installed manual");
     assert(nsame("/apps/manual/readme","10",2) && draws>1);
-    assert(exists85(HISTORY12) && exists85("/apps/gitmini") && !helper12);
+    assert(exists85(HISTORY12) && exists85("/apps/gitmini"));
+    assert(exists85("/apps/gitrefs/HEAD"));
+    clearLog();readonly12=true;
+    gitView144(&console,"HEAD",true);
+    assert(strstr(log713,"Signed release snapshot: 10"));
+    gitView144(&console,"files",false);
+    assert(strstr(log713,"manual.bin") && strstr(log713,"system.bin"));
+    gitView144(&console,"log",false);
+    assert(strstr(log713,"NullOS release 10"));
+    gitFetch144(&console,"/root");
+    assert(strstr(log713,"Fetched release snapshot 10"));
+    assert(repo713(&console,0,"net","check"));
+    assert(strstr(log713,"hostname and catalog signature verified"));
+    readonly12=false;
     char path142[104],cmd142[128],a142[]="-1 file.py",b142[]="-2 file.py";
     assert(locate142("tool",path142)==1 && equal(path142,"/apps/gitmini/tool"));
     assert(locate142("../tool",path142)==0);
@@ -192,6 +216,17 @@ int main(int argc,char **argv){
     prune141();
     assert(!exists85(CACHE141 "Null-system-10.bundle"));
     assert(!exists85(CACHE141 "Null-Any_name.141.bundle"));
+    assert(!https12_get("fail-index",bytes713,MAP141,&n));
+    check(10,true,false,"Rejected update listing signature.");
+    readonly12=true;
+    clearLog();
+    gitFetch144(&console,"/root");
+    assert(strstr(log713,"Rejected update listing signature."));
+    gitView144(&console,"HEAD",true);
+    assert(strstr(log713,"Signed release snapshot: 10"));
+    assert(nsame("/apps/manual/readme","10",2));
+    readonly12=false;
+    puts("PASS: HTTPS-only feed, offline Git snapshot, rejected index retains local state");
     simulated=(Boot11){.running=0,.revision={15,16}};
     restart142(&console,16);assert(!resets && !flushes);
     valid_slots=true;
diff --git a/tools/publish144.py b/tools/publish144.py
new file mode 100644
index 0000000000000000000000000000000000000000..e08e6ee0d7ed0715674066758a0f66535dce1b78
--- /dev/null
+++ b/tools/publish144.py
@@ -0,0 +1,61 @@
+"""Write the catalog and data blocks for feed141, with no generated Python server."""
+import os,shutil,struct,subprocess as sp,sys,tempfile
+from pathlib import Path
+import npkg
+from npkg import repo,need
+
+def snapshot(root,serial):
+    # Only release payload files enter the temporary Git tree.
+    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
+    env.update(GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1',
+               GIT_AUTHOR_DATE='2000-01-01T00:00:00Z',GIT_COMMITTER_DATE='2000-01-01T00:00:00Z')
+    with tempfile.TemporaryDirectory() as temp:
+        def git(*args):
+            return sp.check_output(['git','-c','core.hooksPath='+os.devnull,
+                '-c','user.name=NullOS','-c','user.email=release@nullos.invalid',
+                *args],cwd=temp,env=env,timeout=90)
+        git('init','-q','--template=','-b','main')
+        for file in sorted(root.iterdir()):
+            shutil.copyfile(file,Path(temp)/file.name)
+        git('add','-f','--','.')
+        git('commit','-qm','NullOS release '+str(serial))
+        return npkg.pack2('gitrefs',serial,{'HEAD':git('rev-parse','HEAD'),
+            'files':git('ls-files'),'log':git('log','-1','--format=%h %s')},{})
+
+def publish(serial,iso,packages):
+    need(0<serial<2**32 and repo.KEY.is_file(),'missing serial or signing key')
+    need(32774<=iso.stat().st_size<=24*1024*1024-4096,'bad ISO size')
+    raw=iso.read_bytes()
+    need(raw[32769:32774]==b'CD001','expected ISO9660')
+    out=iso.parent/'https'
+    out.mkdir()
+    rows={};deps={};versions={}
+    def emit(name,rev,data):
+        need(name not in rows and len(rows)<16,'duplicate or excess package: '+name)
+        rows[name]=repo.ROW.pack(name.encode(),rev,len(data),repo.sha(data))
+        versions[name]=rev
+        (out/(name+'.bin')).write_bytes(data)
+    def package(data,internal=False):
+        if data.startswith(b'NPKG\0\0\0\2'):
+            name,rev,doc,requires,_,parts=npkg.unpack2(data)
+            deps[name]=requires
+        else:
+            name,rev,_=npkg.parse(data)
+            doc=data;parts={}
+        need(internal or name!='gitrefs','gitrefs is reserved')
+        emit(name,rev,doc)
+        for leaf,b in parts.items():(out/leaf).write_bytes(b)
+    emit('hello',serial,repo.HELLO)
+    for file in packages:package(npkg.read2(file))
+    emit('system',serial,raw)
+    package(snapshot(out,serial),True)
+    npkg.graph85(deps,versions)
+    msg=b'NUL7'+struct.pack('>I',serial)+b''.join(rows.values())
+    sig=sp.check_output(['openssl','dgst','-sha256','-sign',repo.KEY],input=msg)
+    repo.parse(msg+sig)
+    (out/'index.bin').write_bytes(msg+sig)
+    print('[ HTTPS ] Signed release',serial,', '.join(rows))
+    return out
+if __name__=='__main__':
+    try:publish(int(sys.argv[1]),Path(sys.argv[2]),list(map(Path,sys.argv[3:])))
+    except (OSError,ValueError,sp.CalledProcessError) as e:sys.exit('Release failed: '+str(e))
diff --git a/tools/test-12.py b/tools/test-12.py
index 9de41ee46ffea7b3c99567173323dd6ff91fe4d2..d9b5f45293af09d7310fce8e45092f8e0c5689e0 100644
--- a/tools/test-12.py
+++ b/tools/test-12.py
@@ -16,7 +16,11 @@ class Peer(socketserver.StreamRequestHandler):
                     if len(q)>8192:return
                 name=q.split()[1].split(b'/')[-1]
                 if self.server.artifacts:
-                    data=self.server.artifacts[name]
+                    # A private fixture control exercises the failure path without a relay.
+                    if name==b'fail-index':
+                        self.server.artifacts[b'index']=self.server.artifacts[b'index-bad']
+                        data=b'OK'
+                    else:data=self.server.artifacts[name]
                     s.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n'%len(data)+data)
                     return
                 raw=bytes(range(256))*512+b'\0\1\2'
@@ -57,8 +61,14 @@ def suite(w,lib):
             for off in ([0,7] if name=='localhost' else [-1]):
                 run(w/'probe',str(srv.server_address[1]),str(off))
             if name=='localhost':
-                import feed141
-                files=feed141.assemble(w/'10/https',{'manual':'Null-Any_name.141.bundle'})
+                import feed141,publish144
+                root=w/'direct-release'
+                root.mkdir()
+                iso=root/'NullOS.iso'
+                iso.write_bytes((w/'10/NullOS.iso').read_bytes())
+                directory=publish144.publish(10,iso,[w/'10/gitmini.npkg',w/'10/manual.npkg'])
+                assert not list(root.glob('*.py'))
+                files=feed141.assemble(directory,{'manual':'Null-Any_name.141.bundle'})
                 srv.artifacts={k.encode():v for k,v in files.items()}
                 next_files=feed141.assemble(w/'11/https')
                 srv.artifacts[b'next-index']=next_files['index']
diff --git a/tools/test-144.py b/tools/test-144.py
new file mode 100644
index 0000000000000000000000000000000000000000..a8e1c4e2d6bec830ae48b368e90adf382b1f2c3b
--- /dev/null
+++ b/tools/test-144.py
@@ -0,0 +1,24 @@
+"""Check production builds and ensure the VM never depends on a host daemon."""
+from pathlib import Path
+import subprocess as sp,tempfile
+with tempfile.TemporaryDirectory() as tmp:
+    t=Path(tmp)
+    def compile_unit(name,source,*flags):
+        obj=t/name
+        sp.run(['gcc','-std=c11','-Wall','-Wextra','-Werror','-ffreestanding','-m64',
+                '-Os','-fno-pie','-mno-red-zone','-mgeneral-regs-only',*flags,
+                '-c',source,'-o',obj],check=True)
+        return obj
+    compile_unit('radio.o','kernel/drivers/wifi/ath10k/firmware.c','-DNULLOS_NO_QCA_BLOBS')
+    obj=compile_unit('shell.o','kernel/shell/commands.c','-DNULLOS_BUILD_SERIAL=18u')
+    refs=set(sp.check_output(['nm','-u',obj],text=True).split())
+    assert 'https12_get' in refs and not refs.intersection({'socket_start','socket_pump','socket_done'})
+    strings=obj.read_bytes()
+    for text in (b'Windows helper',b'COM1',b'--helper',b'G FETCH',b'U SOURCE',b'U KERNEL',
+                 b'host staging',b'One-time host code',b'NullOS-staged',b'Host ISO'):
+        assert text not in strings,text
+    assert b'gnano' in strings and b'NullOS 14.4' in strings
+    assert not Path('kernel/shell/wifi.inc').exists()
+    build=Path('tools/build-144.sh').read_text()
+    assert 'publish144.py' in build and 'publish10.py' not in build and 'NullRepo' not in build
+    print('PASS: production shell uses HTTPS, no host RPCs, guest editor and optional radio firmware')
'''.encode()

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,subprocess.CalledProcessError) as error:
        sys.exit('[ FAILED ] '+str(error))

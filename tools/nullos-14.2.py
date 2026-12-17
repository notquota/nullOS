#!/usr/bin/env python3
"""NullOS 14.2 | release 14.1 | Linux / Codespaces.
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
    need(hashlib.sha256(DIFF).hexdigest()=='ac51a59016eb41a6a00c78fbc78c483025ecb9e32ed931f95f9405fdfb3f52bb','Damaged installer')
    if args.show:
        sys.stdout.buffer.write(DIFF)
        return
    root=Path.cwd()
    need((root/'tools/build-141.sh').is_file(),'Run at the release 14.1 repo root.')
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
        need(16<=serial<=4294967295,'Use an unused integer release serial >=16.')
        need(not any(p.is_dir() for p in root.glob(f'build-*-{serial}')),'Build serial already used locally.')
        need((Path.home()/'.config/nullos/release713.pem').is_file(),'Local signing key unavailable.')
        for name in ['firmware-6.bin','board-2.bin']:
            need((root/'firmware/ath10k/QCA9377/hw1.0'/name).is_file(),'Missing local Wi-Fi firmware '+name)
    with tempfile.TemporaryDirectory(prefix='nullos-142-') as stage:
        for d in ('boot','kernel','tools','userspace'):
            shutil.copytree(d,Path(stage)/d,ignore=shutil.ignore_patterns(
                '__pycache__','*.img','*.iso','*.pem','*.bundle','*.vdi'))
        if not installed:
            result=patch(stage)
            need(result.returncode==0,result.stderr.decode())
        for test in ['test-142.py','test-11.py','test-12.py']:
            print('[ TEST ]',test,flush=True)
            subprocess.run([sys.executable,'-B','tools/'+test],check=True,cwd=stage,
                           env=dict(os.environ,PYTHONOPTIMIZE='0',PYTHONDONTWRITEBYTECODE='1'))
    if args.check:
        print('[ OK ] Tests passed. Source tree unchanged.')
        return
    if not installed:
        result=patch(root)
        need(result.returncode==0,result.stderr.decode())
    print('[ OK ] 14.2 sources installed. Undo with --undo.',flush=True)
    if args.build is not None:
        subprocess.run(['bash','tools/build-142.sh',str(args.build)],check=True)
    else:
        print('Next: bash tools/build-142.sh NEW_SERIAL')

DIFF=r'''diff --git a/kernel/shell/ast.inc b/kernel/shell/ast.inc
index 275a7cf92d66a028b897b140f72b96de21625781..031437d19f9aa7ce84abb7a3bc101d12bc451418 100644
--- a/kernel/shell/ast.inc
+++ b/kernel/shell/ast.inc
@@ -237,9 +237,9 @@ static void ast_run(struct vga_console *c,const struct shell_session *s,
     if(equal(arg,"pkg")) {ast_pkg(c,s,rest);return;}
     if(*rest) {ast_reference(c,arg);return;}
     if(equal(arg,"version") || equal(arg,"--version")) {
-        print_line(c,"AST 3.0  |  NullOS 14.1  |  net 12  |  x86_64");
+        print_line(c,"AST 3.0  |  NullOS 14.2  |  net 12  |  x86_64");
 #if defined(NULLOS_BUILD_SERIAL) && NULLOS_BUILD_SERIAL
-        metric(c,"Kernel build: 14.1  |  release serial: ",NULLOS_BUILD_SERIAL);
+        metric(c,"Kernel build: 14.2  |  release serial: ",NULLOS_BUILD_SERIAL);
 #endif
     } else if(equal(arg,"info")) {
         ast_heading(c,"NullOS x86_64");
diff --git a/kernel/shell/boot11.inc b/kernel/shell/boot11.inc
index 8bab4e12bd95686872214430a29de5448d83a1c9..3b5ff5b7bc6827caf04af2b30d284c48acf3ebf8 100644
--- a/kernel/shell/boot11.inc
+++ b/kernel/shell/boot11.inc
@@ -32,7 +32,21 @@ static void display11(void *ctx,const char *phase,unsigned pct)
     }
     vga_progress10(ctx,detail,msg);
 }
-static void stage11(struct vga_console *c)
+static void restart142(struct vga_console *c,unsigned serial){
+    Boot11 info;
+    if(!boot_info11(&info) || info.running>1 || info.revision[info.running]>=serial ||
+       info.revision[info.running^1u]!=serial){
+        print_line(c,"Reboot skipped. Check ast boot status.");return;
+    }
+    print_line(c,"Verified new kernel. Rebooting...");
+    if(!ata_sync12()){print_line(c,"Disk flush failed. Reboot cancelled.");return;}
+    if(power12(true)){
+        uint64_t start=timer_ticks();
+        while(timer_ticks()-start<150)__asm__ volatile("hlt" ::: "memory");
+    }
+    print_line(c,"Automatic reboot unavailable. Reboot manually.");
+}
+static void stage11(struct vga_console *c,bool automatic)
 {
     uint32_t n;
     if(!nullfs_read_file(INDEX713,index713,CAT_MAX,&n)){
@@ -49,6 +63,7 @@ static void stage11(struct vga_console *c)
     vga_putc(c,'\n');
     tag10(c,!why,why?why:pending?"Verified inactive slot. Reboot to activate.":"Running ISO is current.");
     history12(c,be713(index713+4),why?"kernel stage failed":pending?"verified next boot":"running image current");
+    if(automatic && !why && pending)restart142(c,be713(index713+4));
     if(why) print_line(c,"No package rollback. Retry with ast boot stage.");
 }
 static void ast_boot11(struct vga_console *c,const char *command)
@@ -56,7 +71,7 @@ static void ast_boot11(struct vga_console *c,const char *command)
     if(!boot_vdi11()){
         print_line(c,"Legacy or optical boot. No slot writes. Boot the Chapter 11 VDI.");return;
     }
-    if(equal(command,"stage")){stage11(c);return;}
+    if(equal(command,"stage")){stage11(c,false);return;}
     if(*command && !equal(command,"status")){print_line(c,"Usage: ast boot [status|stage]");return;}
     Boot11 info;
     if(!boot_info11(&info)){tag10(c,false,"Boot disk marker or running header mismatch.");return;}
diff --git a/kernel/shell/commands.c b/kernel/shell/commands.c
index 06c623b8c13c8ff703f96e099b82cf115707dbd3..5c07f4bd369a15732167ea1c9fe89d7b61aed50c 100644
--- a/kernel/shell/commands.c
+++ b/kernel/shell/commands.c
@@ -1522,9 +1522,17 @@ bool commands_execute(
                   equal(line,"lx") || equal(line,"lxinfo"),argument);
         return true;
     }
+    if(equal(line,"python")){
+        launch142(console,cwd,session->uid,line,argument);return true;
+    }
     if(equal(line,"git") || equal(line,"gnano")){
         if(session->uid) print_line(console,"Root required.");
-        else if(equal(line,"git")) git_cmd9(console,cwd,argument);
+        else if(equal(line,"git")){
+            if(exists85("/apps/git/git")){
+                char cmd[SHELL_LINE_CAPACITY+32]="/apps/git/git ";
+                append85(cmd,argument);execute142(console,cwd,0,false,false,cmd,true);
+            }else git_cmd9(console,cwd,argument);
+        }
         else gnano9(console,cwd,session,cfg,argument,input);
         return true;
     }
@@ -1877,10 +1885,7 @@ bool commands_execute(
 
     } else {
 
-        print_line(
-            console,
-            "Unknown command. Use help."
-        );
+        launch142(console,cwd,session->uid,line,argument);
     }
 
     return true;
diff --git a/kernel/shell/help.c b/kernel/shell/help.c
index a499daeeb207dddb8066123934746e3b58690960..20ec3e4a2bab96425b64fa15607ff0ce764ebbf6 100644
--- a/kernel/shell/help.c
+++ b/kernel/shell/help.c
@@ -13,10 +13,12 @@ static const struct help_entry entries[] = {
     {"AST","ast","ast drivers [list|status]","List built-ins and available checks."},
     {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
     {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
-    {"AST","ast","ast update [--plan | --index]","Update apps and stage a changed system image."},
+    {"AST","ast","ast update [--plan | --index]","Update apps and reboot after a verified kernel upgrade."},
     {"AST","ast","ast boot [status|stage]","Inspect VDI slots or retry the kernel update."},
     {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
     {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
+    {"Processes","python","python [-1|-2] FILE.py","Run NPy scripts. Default Python 2 syntax subset."},
+    {"Processes","program","NAME [ARGS]","Run /bin or a unique signed package executable as root."},
     {"Processes","lx","lx APP --out /root/NEW","Save a new file after successful exit."},
     {"Processes","lx","lx APP --tty","Allow terminal input and ANSI colors for 30s."},
     {"Tools","git","git help","Git release history and local blob hashes."},
diff --git a/kernel/shell/launch142.inc b/kernel/shell/launch142.inc
new file mode 100644
index 0000000000000000000000000000000000000000..d0e0f565aa187728b7761c119b7ba1e613fba704
--- /dev/null
+++ b/kernel/shell/launch142.inc
@@ -0,0 +1,49 @@
+/* Lookup is separate from appFile89's full installed package verification. */
+static int locate142(const char *name,char *path)
+{
+    if(!*name || *name=='.' || length(name)>NULLFS_NAME_MAX)return 0;
+    for(unsigned j=0;name[j];j++)if(name[j]=='/' || space(name[j]))return 0;
+    if(equal(name,"nread")){copy_string(path,name);return 1;}
+    struct nullfs_entry e,d;
+    path85(path,"/bin",name);
+    if(nullfs_lookup(path,&e) && e.type==NULLFS_FILE)return 1;
+    unsigned found=0;
+    for(unsigned i=0;i<NULLFS_ROOT_ENTRIES;i++){
+        if(!nullfs_entry_at_path("/apps",i,&d) || d.type!=NULLFS_DIRECTORY || !nname(d.name))continue;
+        char base[48],candidate[104];
+        path85(base,"/apps",d.name);
+        path85(candidate,base,name);
+        if(!nullfs_lookup(candidate,&e) || e.type!=NULLFS_FILE)continue;
+        if(found)return -1;
+        copy_string(path,candidate);found++;
+    }
+    return (int)found;
+}
+static const char *python142(char *args,char *cmd){
+        bool one=args[0]=='-' && args[1]=='1' && (!args[2] || space(args[2]));
+        if(one || (args[0]=='-' && args[1]=='2' && (!args[2] || space(args[2]))))args=split(args);
+        if(!*args || (*args=='-' && !equal(args,"--version"))){
+            return 0;
+        }
+        copy_string(cmd,one?"/apps/npy/python1 ":"/apps/npy/python2 ");
+        if(!equal(args,"--version"))append85(cmd,"--file ");
+        return args;
+}
+static void launch142(struct vga_console *c,char *cwd,unsigned uid,const char *name,char *args)
+{
+    if(uid){print_line(c,"Use sudo to launch installed programs.");return;}
+    char path[104],cmd[SHELL_LINE_CAPACITY+128];
+    if(equal(name,"python")){
+        const char *script=python142(args,cmd);
+        if(!script){print_line(c,"python [-1|-2] FILE.py | --version (default -2)");return;}
+        args=(char*)script;
+    }else{
+        int match=locate142(name,path);
+        if(match<0){print_line(c,"Multiple packages match. Use lx or exec with the full path.");return;}
+        if(!match){print_line(c,"Command not found. Use help or ast installed.");return;}
+        copy_string(cmd,path);append85(cmd," ");
+    }
+    if(length(cmd)+length(args)>=sizeof cmd){print_line(c,"Arguments too long.");return;}
+    append85(cmd,args);
+    execute142(c,cwd,uid,false,false,cmd,true);
+}
diff --git a/kernel/shell/native89.inc b/kernel/shell/native89.inc
index 4ca43de597ffad746753b72cbba0ad1a06cbb6a0..92b4d2d7ac41f1d78813cc42ecfa54c32b8524b7 100644
--- a/kernel/shell/native89.inc
+++ b/kernel/shell/native89.inc
@@ -55,7 +55,7 @@ static bool wait89(struct vga_console *c,uint64_t id,bool tty)
     }
     print_line(c,"exec: task no longer present.");return false;
 }
-static void command89(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args)
+static void execute142(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args,bool detect)
 {
     if(uid){print_line(c,"Administrator required for native applications.");return;}
     unsigned len=length(args);
@@ -77,6 +77,8 @@ static void command89(struct vga_console *c,char *cwd,unsigned uid,bool probe,bo
         data=image;
     }
     struct info89 info;
+    if(detect && image && ancestor("/apps",path))
+        compat=linux813(data,n,0,0,&info);
     if(!(compat?linux813:native89)(data,n,0,0,&info)){
         print_line(c,compat?"NullCompat: expected relocation-free Linux x86-64 PIE.":"Unsupported NullOS ELF or unresolved import.");goto done;
     }
@@ -125,3 +127,8 @@ done:
     if(image) kvfree(image);
     if(input) kvfree(input);
 }
+
+static void command89(struct vga_console *c,char *cwd,unsigned uid,bool probe,bool compat,char *args){
+    execute142(c,cwd,uid,probe,compat,args,false);
+}
+#include "launch142.inc"
diff --git a/kernel/shell/update10.inc b/kernel/shell/update10.inc
index ab8e6cd504d4a05d6ed6c4c5c4eceb05385731ea..e99e49f634a44d0ec8e346543b97f2543e82e2c5 100644
--- a/kernel/shell/update10.inc
+++ b/kernel/shell/update10.inc
@@ -321,7 +321,7 @@ static void update10(struct vga_console *c,const char *cwd,bool preview,bool log
         Boot11 b;
         if(!helper12 && !tx85.used && !up10.refresh && boot_info11(&b) &&
            b.revision[b.running]==up10.serial) return;
-        stage11(c);
+        stage11(c,true);
     }
     else if(tx85.used || up10.refresh)history12(c,up10.serial,"packages checked");
     if(!ok && !preview && up10.serial)history12(c,up10.serial,"update failed");
diff --git a/tools/RELEASE-14.2.md b/tools/RELEASE-14.2.md
new file mode 100644
index 0000000000000000000000000000000000000000..c99c376b541ef851459771f9dbca8ca9e93db532
--- /dev/null
+++ b/tools/RELEASE-14.2.md
@@ -0,0 +1,56 @@
+# NullOS 14.2 (release serial 16 or later)
+
+Run the supplied installer from the 14.1 checkout in Linux or Codespaces.
+--check tests a temp copy. --build 16 installs and builds with your existing
+local firmware and key. --show prints the patch. --undo reverses the source
+patch if it still applies. Build outputs, published feeds and disks are separate.
+For later builds use bash tools/build-142.sh NEW_SERIAL [additional.npkg ...].
+Build-141 does not include the new NPy package.
+
+The signed feed goes in the repository root updates/. The builder never pushes.
+To use the GitHub feed, publish the generated index and all the matching
+Null-*.bundle files together on main, then run ast update --plan and ast update.
+Alternatively run the existing trusted Windows helper against the new
+build-142-16/NullPackages.bundle and run ast update --helper in the VM.
+Use the existing A/B VDI. Check ast boot status before the first manual
+reboot from 14.1. Starting in 14.2, ast update requests a reboot after a
+verified newer candidate and a successful disk flush. An interrupted update
+can be retried with ast boot stage, which keeps reboot manual. Application
+changes may commit before kernel staging. Keep the previous recovery ISO.
+
+## Launching applications as administrator
+
+    hello
+    lprobe
+    nview --file /apps/npy/demo.py
+    python --version
+    python /apps/npy/demo.py
+    python -1 /apps/npy/demo.py
+    python -2 /apps/npy/demo.py
+    git hash-object /apps/npy/demo.py
+
+Use sudo for each from an authorized regular user. Built-ins take precedence.
+The launcher checks nread, /bin and unique package names /apps/PACKAGE/NAME.
+Resolve duplicates with lx /apps/PACKAGE/NAME or exec /apps/PACKAGE/NAME.
+The latter uses the NullOS ABI. lx requires a relocation-free x86-64 Linux
+static PIE with the supported syscall subset. Existing limits include 512 KiB
+per executable, a single explicit input file, 8192 output bytes and a time
+budget. Git uses an installed /apps/git/git when one exists, otherwise the
+existing gitmini hash and relay verbs. No desktop Git, Doom engine or game
+data are bundled. Ordinary Windows and dynamically linked Linux programs
+require additional runtime support.
+
+## NPy
+
+Two native executables in the signed npy package implement a small legacy
+Python syntax subset. This is an independent interpreter, not CPython.
+Default mode is -2. Both modes support print statements, comments, variables,
+signed 64-bit integers, strings, basic arithmetic, comparisons, len, str, int,
+if/else, while, and for over range or xrange with up to three arguments.
+Mode 2 adds +=, -=, *=, /=, %=, // and numeric True/False. Use one statement
+per line and indent blocks. Unsupported syntax includes imports, function and
+class definitions, floats, collections, chained comparisons and multi-line
+expressions. There is no standard library or interactive prompt. Unsupported
+code can differ from Python or fail. The runner accepts one script up to
+16 KiB, 512 nonempty lines, 64 variables, strings up to 127 bytes and
+50,000 execution steps. A successful program prints Exit status: 0.
diff --git a/tools/build-142.sh b/tools/build-142.sh
new file mode 100644
index 0000000000000000000000000000000000000000..0d56e92a54000a9a7fe93b8cbd195e13ccd6ece1
--- /dev/null
+++ b/tools/build-142.sh
@@ -0,0 +1,47 @@
+#!/usr/bin/env bash
+# Build a local signed NullOS ISO and release bundle.
+set -euo pipefail
+cd "$(dirname "$0")/.."
+
+serial=${1:?usage: bash tools/build-142.sh NEW_SERIAL [extra.npkg ...]}
+shift
+
+[[ $serial =~ ^[1-9][0-9]{0,9}$ ]] &&
+    ((serial >= 16 && serial <= 4294967295)) || {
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
+out="build-142-$serial"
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
+bash userspace/npy/build.sh "$out" "$serial"
+NULLOS_BUILD_SERIAL="$serial" bash tools/build.sh "$out" 1024
+bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-14.2.iso"
+
+python3 tools/publish10.py "$serial" "$out/NullOS-14.2.iso" \
+    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$out/npy.npkg" "$@" | sed '/^Copy to Windows:/d; /^For HTTPS hosting/d'
+
+python3 tools/branch10.py "$out/NullPackages.bundle"
+
+python3 tools/feed141.py "$out/https"
+echo "[ OK ] ISO: $out/NullOS-14.2.iso"
+echo "[ OK ] Signed release: $out/NullPackages.bundle"
+echo "[ OK ] Local build only; nothing was published."
diff --git a/tools/model10.c b/tools/model10.c
index b57c2d48b813e1554ad939fb52e5430fe01f8608..e7bd8e483485d388d12aae351a3052d5ba282e52 100644
--- a/tools/model10.c
+++ b/tools/model10.c
@@ -123,7 +123,12 @@ int main(void){
 #else
 void net_poll(void){}
 bool boot_vdi11(void){return false;}
-bool boot_info11(Boot11 *b){(void)b;return false;}
+static bool valid_slots,flush_ok;
+static unsigned resets,flushes;
+static Boot11 simulated;
+bool boot_info11(Boot11 *b){*b=simulated;return valid_slots;}
+bool ata_sync12(void){flushes++;return flush_ok;}
+bool power12(bool reboot){assert(reboot && flush_ok);resets++;return false;}
 const char *boot_stage11(const uint8_t *p,unsigned n,pull11 pull,progress11 show,void *ctx,bool *pending){
     (void)p;(void)n;(void)pull;(void)show;(void)ctx;(void)pending;abort();
 }
@@ -147,6 +152,13 @@ int main(int argc,char **argv){
     check(10,false,false,"Installed manual");
     assert(nsame("/apps/manual/readme","10",2) && draws>1);
     assert(exists85(HISTORY12) && exists85("/apps/gitmini") && !helper12);
+    char path142[104],cmd142[128],a142[]="-1 file.py",b142[]="-2 file.py";
+    assert(locate142("tool",path142)==1 && equal(path142,"/apps/gitmini/tool"));
+    assert(locate142("../tool",path142)==0);
+    assert(equal(python142("file.py",cmd142),"file.py") && equal(cmd142,"/apps/npy/python2 --file "));
+    assert(equal(python142(a142,cmd142),"file.py") && equal(cmd142,"/apps/npy/python1 --file "));
+    assert(equal(python142(b142,cmd142),"file.py") && equal(cmd142,"/apps/npy/python2 --file "));
+    assert(!python142("-3 file.py",cmd142));
     check(10,false,true,"index is current");
     assert(exists85(CACHE141 "Null-Any_name.141.bundle"));
     check(10,true,false,"Preview only.");
@@ -172,6 +184,13 @@ int main(int argc,char **argv){
     prune141();
     assert(!exists85(CACHE141 "Null-system-10.bundle"));
     assert(!exists85(CACHE141 "Null-Any_name.141.bundle"));
+    simulated=(Boot11){.running=0,.revision={15,16}};
+    restart142(&console,16);assert(!resets && !flushes);
+    valid_slots=true;
+    restart142(&console,15);restart142(&console,17);assert(!resets && !flushes);
+    restart142(&console,16);assert(!resets && flushes==1);
+    flush_ok=true;restart142(&console,16);assert(resets==1 && flushes==2);
+    puts("PASS: installed lookup, Python flags, reboot gate and failed disk flush");
     puts("PASS: 14.1 signed listing, filenames, cache, no-write repeat, ISO blocks and corruption");
     fclose(disk);
     puts("PASS: direct signed catalog, no-write login/plan, NPKG install + history, relay calls forbidden");
diff --git a/tools/test-142.py b/tools/test-142.py
new file mode 100644
index 0000000000000000000000000000000000000000..8f08a25e6ef04996d577437ec0038b4a530e5804
--- /dev/null
+++ b/tools/test-142.py
@@ -0,0 +1,34 @@
+"""Local user program build, script semantics and NullOS loader checks."""
+import subprocess as sp
+import tempfile
+from pathlib import Path
+
+def run(*cmd):
+    sp.run(cmd,check=True,timeout=60)
+
+with tempfile.TemporaryDirectory(prefix='npy-') as tmp:
+    d=Path(tmp)
+    run('bash','userspace/npy/build.sh',d,'16')
+    run('bash','userspace/native/native.sh',d)
+    py1,py2=(d/'npy'/name for name in ('python1','python2'))
+    run('gcc','-std=c11','-Wall','-Wextra','-Werror','-Os','-I.','-no-pie','-Wl,-z,noexecstack',
+        'userspace/ch9/model.c','kernel/process/elf.c','kernel/process/native.c','kernel/process/user_task.c',
+        d/'libnull.so.blob.o','-o',d/'loader')
+    run(d/'loader',py1,py2,py1)
+    def script(exe,src,expected,code=0):
+        f=d/'example.py'
+        f.write_text(src)
+        got=sp.run([exe,f],timeout=3,capture_output=True,text=True)
+        if got.returncode!=code or got.stdout!=expected:
+            raise AssertionError((src,code,expected,got.returncode,got.stdout))
+    for exe in (py1,py2):
+        assert sp.check_output([exe,d/'npy/demo.py'],timeout=3)==b'Hello from NullOS!\nSum: 15\n'
+        script(exe,'x = 0\nfor i in range(1, 6):\n    x = x + i\nprint "sum", x\n','sum 15\n')
+        script(exe,'print 5 + 3 * 2, -7/2, -7%2, "a"*3\n','11 -4 1 aaa\n')
+        script(exe,'x=3\nwhile x:\n    if x == 2:\n        print "two"\n    else:\n        print x\n    x=x-1','3\ntwo\n1\n')
+        script(exe,'print 2/0','NPy line 1: division by zero\n',1)
+        script(exe,'import subprocess','NPy line 1: syntax error\n',1)
+        script(exe,'print "x"*99999','NPy line 1: string too long\n',1)
+    script(py2,'n = 1\nn += 4\nprint n // 2, len("hey"), int("5")','2 3 5\n')
+    script(py1,'n = 1\nn += 4','NPy line 2: syntax error\n',1)
+    print('PASS: NPy modes, scripts, errors and bounds')
diff --git a/userspace/npy/build.sh b/userspace/npy/build.sh
new file mode 100644
index 0000000000000000000000000000000000000000..989d66de13f177dcc542ae9c137932bb2de632ce
--- /dev/null
+++ b/userspace/npy/build.sh
@@ -0,0 +1,16 @@
+#!/usr/bin/env bash
+set -euo pipefail
+out=${1:?output directory}
+mkdir -p "$out/npy"
+gcc -m64 -c userspace/compat/start.S -o "$out/nstart.o"
+for mode in 1 2; do
+    gcc -std=c11 -m64 -Os -ffreestanding -fno-builtin -fPIE -mgeneral-regs-only \
+        -mno-red-zone -fno-stack-protector -fcf-protection=none -fno-asynchronous-unwind-tables \
+        -fno-unwind-tables -fno-jump-tables -Wall -Wextra -Werror -DMODE="$mode" \
+        -c userspace/npy/interpreter.c -o "$out/npy$mode.o"
+    ld -m elf_x86_64 -pie --no-dynamic-linker --hash-style=sysv -z noexecstack -z separate-code \
+        -z max-page-size=4096 --build-id=none -e _start -o "$out/npy/python$mode" \
+        "$out/nstart.o" "$out/npy$mode.o"
+done
+cp userspace/npy/demo.py "$out/npy/demo.py"
+python3 tools/npkg.py build npy "${2:-1}" "$out/npy" "$out/npy.npkg"
diff --git a/userspace/npy/demo.py b/userspace/npy/demo.py
new file mode 100644
index 0000000000000000000000000000000000000000..2ed4361cc3efcfa6a8214ee09ed9713c92de8a32
--- /dev/null
+++ b/userspace/npy/demo.py
@@ -0,0 +1,5 @@
+print "Hello from NullOS!"
+total = 0
+for i in range(1, 6):
+    total = total + i
+print "Sum:", total
diff --git a/userspace/npy/interpreter.c b/userspace/npy/interpreter.c
new file mode 100644
index 0000000000000000000000000000000000000000..e67257e2b47529bd330c8393dc74f1e025958d29
--- /dev/null
+++ b/userspace/npy/interpreter.c
@@ -0,0 +1,276 @@
+/* NPy: deliberately bounded interpreter for a subset of legacy Python.
+ * No host service, imports, filesystem writes or ambient file access. */
+#include "../compat/linux.h"
+enum { TEXT=128, MAXLINES=512, VARS=64, LIMIT=16384 };
+typedef struct { long n; int string; char text[TEXT]; } Value;
+typedef struct { char name[32]; Value val; } Var;
+typedef struct { char *s; unsigned indent,number; } Line;
+static char source[LIMIT+2],*p;
+static Line lines[MAXLINES];
+static Var vars[VARS];
+static unsigned count,nvars,where,steps,depth;
+static const char *error;
+static int eq(const char *a,const char *b){
+    while(*a && *a==*b){a++;b++;}
+    return *a==*b;
+}
+static void fail(const char *s){if(!error)error=s;}
+static void emit(const char *s){if(!error && say(s))fail("output limit");}
+static void space(void){while(*p==' '||*p=='\t')p++;}
+static int alpha(char c){return c=='_'||(c>='A'&&c<='Z')||(c>='a'&&c<='z');}
+static int digit(char c){return c>='0'&&c<='9';}
+static int take(const char *s){
+    space();char *q=p;
+    for(const char *a=s;*a;a++)if(*q++!=*a)return 0;
+    if(alpha(*s)&&(alpha(*q)||digit(*q)))return 0;
+    p=q;return 1;
+}
+static void expect(const char *s){if(!take(s))fail("syntax error");}
+static void end(void){space();if(*p && *p!='#')fail("unexpected text");}
+static void name(char *s){
+    space();unsigned i=0;
+    if(!alpha(*p))fail("expected identifier");
+    while(alpha(*p)||digit(*p)){
+        if(i==31){fail("name too long");break;}
+        s[i++]=*p++;
+    }
+    s[i]=0;
+}
+static Var *lookup(const char *s,int create){
+    for(unsigned i=0;i<nvars;i++)if(eq(s,vars[i].name))return &vars[i];
+    if(!create || nvars==VARS){fail(create?"too many variables":"unknown variable");return &vars[0];}
+    Var *v=vars+nvars++;
+    for(unsigned i=0;s[i];i++)v->name[i]=s[i];
+    return v;
+}
+static Value num(long n){Value v={.n=n};return v;}
+static void add(Value *v,char c){
+    if(v->n>=TEXT-1){fail("string too long");return;}
+    v->text[v->n++]=c;v->text[v->n]=0;
+}
+static Value string(Value v){
+    if(v.string)return v;
+    Value s={.string=1};char buf[32];
+    if(v.n<0)add(&s,'-');
+    char *q=decimal(buf+32,v.n<0?0ul-(unsigned long)v.n:(unsigned long)v.n);
+    while(*q)add(&s,*q++);
+    return s;
+}
+static long integer(Value v){
+    if(v.string){fail("integer required");return 0;}
+    return v.n;
+}
+static long digits(void){
+    long n=0;
+    if(!digit(*p))fail("expected integer");
+    while(digit(*p)){
+        if(__builtin_mul_overflow(n,10L,&n)||__builtin_add_overflow(n,(long)(*p-'0'),&n)){
+            fail("integer overflow");return 0;
+        }
+        p++;
+    }
+    return n;
+}
+static Value expr(unsigned prec);
+static Value atom(void){
+    space();
+    if(take("(")){Value v=expr(0);expect(")");return v;}
+    if(take("-")){
+        long n=integer(expr(4));
+        if(__builtin_sub_overflow(0L,n,&n))fail("integer overflow");
+        return num(n);
+    }
+    if(digit(*p))return num(digits());
+    if(*p=='\''||*p=='"'){
+        char quote=*p++;Value v={.string=1};
+        while(*p && *p!=quote && !error){
+            char c=*p++;
+            if(c=='\\'){
+                if(!*p)break;
+                c=*p++;
+                if(c=='n')c='\n';
+                else if(c=='t')c='\t';
+                else if(c!='\\' && c!='"' && c!='\'')fail("unsupported escape");
+            }
+            add(&v,c);
+        }
+        if(*p!=quote)fail("unterminated string");else p++;
+        return v;
+    }
+    char key[32];name(key);
+    if(MODE==2 && (eq(key,"True")||eq(key,"False")))return num(eq(key,"True"));
+    if(!take("("))return lookup(key,0)->val;
+    Value a=expr(0);expect(")");
+    if(eq(key,"len") && a.string)return num(a.n);
+    if(eq(key,"str"))return string(a);
+    if(eq(key,"int")){
+        if(!a.string)return a;
+        char *saved=p;p=a.text;space();int neg=take("-");
+        long n=digits();space();if(*p)fail("bad integer");p=saved;
+        return num(neg?-n:n);
+    }
+    fail("unsupported function or argument");return num(0);
+}
+static Value combine(Value a,char op,int pair,Value b){
+    if(op=='='||op=='!'||op=='<'||op=='>'){
+        int cmp=(a.n>b.n)-(a.n<b.n);
+        if(a.string!=b.string){
+            if(op!='=' && op!='!')fail("mixed comparison");
+            cmp=1;
+        }else if(a.string){
+            unsigned i=0;
+            while(a.text[i] && a.text[i]==b.text[i])i++;
+            cmp=(unsigned char)a.text[i]-(unsigned char)b.text[i];
+        }
+        return num(op=='='?cmp==0:op=='!'?cmp!=0:op=='<'?cmp<pair:cmp> -pair);
+    }
+    if(a.string && b.string && op=='+'){
+        for(long j=0;j<b.n;j++)add(&a,b.text[j]);
+        return a;
+    }
+    if(op=='*' && a.string!=b.string){
+        if(b.string){Value tmp=a;a=b;b=tmp;}
+        Value v={.string=1};
+        if(a.n)for(long j=0;j<b.n && !error;j++)for(long i=0;i<a.n;i++)add(&v,a.text[i]);
+        return v;
+    }
+    long x=integer(a),y=integer(b),z=0;
+    if(op=='/'||op=='%'){
+        if(!y){fail("division by zero");return num(0);}
+        if(x==INT64_MIN && y==-1){fail("integer overflow");return num(0);}
+        long r=x%y;int adjust=r && ((x<0)!=(y<0));
+        z=op=='/'?x/y-adjust:(adjust?r+y:r);
+    }else if(op=='+'?__builtin_add_overflow(x,y,&z):op=='-'?__builtin_sub_overflow(x,y,&z):
+             __builtin_mul_overflow(x,y,&z))fail("integer overflow");
+    return num(z);
+}
+static Value expr(unsigned prec){
+    if(error || depth>=16){fail("expression too deep");return num(0);}
+    depth++;
+    Value v=atom();
+    while(!error){
+        space();char op=*p;
+        unsigned rank=(op=='*'||op=='/'||op=='%')?3:(op=='+'||op=='-')?2:
+            (op=='<'||op=='>'||op=='='||op=='!')?1:0;
+        if(rank<=prec)break;
+        p++;
+        int pair=rank==1 && *p=='=';
+        if(pair)p++;
+        if(!pair && (op=='!'||op=='=')){fail("expected == or !=");break;}
+        if(MODE==2 && op=='/' && *p=='/')p++;
+        Value rhs=expr(rank);
+        if(!error)v=combine(v,op,pair,rhs);
+    }
+    depth--;return v;
+}
+static void simple(void){
+    if(take("pass")){end();return;}
+    if(take("print")){
+        space();
+        if(*p && *p!='#'){
+            for(;;){
+                Value v=string(expr(0));emit(v.text);
+                if(error || !take(","))break;
+                emit(" ");space();if(!*p || *p=='#')return;
+            }
+        }
+        end();emit("\n");return;
+    }
+    char key[32];name(key);space();
+    char op=0;
+    if(MODE==2 && (*p=='+'||*p=='-'||*p=='*'||*p=='/'||*p=='%'))op=*p++;
+    expect("=");Value v=expr(0);end();
+    if(error)return;
+    Var *dst=lookup(key,!op);
+    if(!error)dst->val=op?combine(dst->val,op,0,v):v;
+}
+static unsigned body(unsigned at,unsigned stop){
+    unsigned i=at+1;
+    while(i<stop && lines[i].indent>lines[at].indent)i++;
+    if(i==at+1)fail("expected indented block");
+    return i;
+}
+static int tick(void){
+    if(++steps>50000)fail("step limit reached");
+    return !error;
+}
+static void run(unsigned at,unsigned stop,unsigned level){
+    if(at>=stop || error)return;
+    if(level>12){fail("too many nested blocks");return;}
+    unsigned indent=level?lines[at].indent:0;
+    while(at<stop && !error){
+        where=lines[at].number;p=lines[at].s;
+        if(!tick())return;
+        if(lines[at].indent!=indent){fail("unexpected indentation");return;}
+        int loop=take("while");
+        if(loop || take("if")){
+            char *condition=p;unsigned next=body(at,stop);
+            int yes=0;
+            do{
+                p=condition;where=lines[at].number;
+                yes=expr(0).n!=0;expect(":");end();
+                if(!yes || error)break;
+                run(at+1,next,level+1);
+            }while(loop && tick());
+            if(!loop && next<stop && lines[next].indent==indent){
+                p=lines[next].s;
+                if(take("else")){
+                    where=lines[next].number;expect(":");end();
+                    unsigned after=body(next,stop);
+                    if(!yes)run(next+1,after,level+1);
+                    next=after;
+                }
+            }
+            at=next;
+        }else if(take("for")){
+            char key[32];name(key);expect("in");
+            if(!take("range"))expect("xrange");
+            expect("(");long start=0,limit=integer(expr(0)),step=1;
+            if(take(",")){
+                start=limit;limit=integer(expr(0));
+                if(take(","))step=integer(expr(0));
+            }
+            expect(")");expect(":");end();
+            if(!step)fail("zero range step");
+            unsigned next=body(at,stop);
+            for(long i=start;(step>0?i<limit:i>limit) && tick();){
+                lookup(key,1)->val=num(i);
+                run(at+1,next,level+1);
+                if(__builtin_add_overflow(i,step,&i))break;
+            }
+            at=next;
+        }else{simple();at++;}
+    }
+}
+int main(int argc,char **argv){
+    if(argc!=2){say("NPy expects one script\n");return 2;}
+    if(eq(argv[1],"--version"))return say(MODE==2?"NPy 14.2 (Python 2 subset)\n":"NPy 14.2 (Python 1 subset)\n");
+    long fd=call3(257,-100,(long)argv[1],0);
+    if(fd<0){say("Cannot open script\n");return 2;}
+    unsigned used=0;
+    while(used<=LIMIT){
+        long n=call3(0,fd,(long)(source+used),LIMIT+1-used);
+        if(n<0){say("Read failed\n");return 2;}
+        if(!n)break;
+        used+=(unsigned)n;
+    }
+    call3(3,fd,0,0);
+    if(used>LIMIT){say("Script exceeds 16 KiB\n");return 2;}
+    for(unsigned i=0;i<used;i++)if(!source[i]){say("NUL in script\n");return 2;}
+    unsigned row=1;
+    for(unsigned i=0;i<used;row++){
+        unsigned begin=i;
+        while(i<used && source[i]!='\n')i++;
+        source[i++]=0;
+        if(i>=2 && source[i-2]=='\r')source[i-2]=0;
+        char *q=source+begin;unsigned col=0;
+        while(*q==' '||*q=='\t'){col=*q==' '?col+1:(col+8)&~7u;q++;}
+        if(*q && *q!='#'){
+            if(count==MAXLINES){say("Too many lines\n");return 2;}
+            lines[count++]=(Line){q,col,row};
+        }
+    }
+    run(0,count,0);
+    if(!error)return 0;
+    char buf[32];say("NPy line ");say(decimal(buf+32,where));say(": ");say(error);say("\n");return 1;
+}
'''.encode()

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,subprocess.CalledProcessError) as error:
        sys.exit('[ FAILED ] '+str(error))

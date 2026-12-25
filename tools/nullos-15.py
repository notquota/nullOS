#!/usr/bin/env python3
"""NullOS 15 desktop/profile foundation installer.

Run from the repository root:
  python3 tools/nullos-15.py --check
  python3 tools/nullos-15.py
  python3 tools/nullos-15.py --undo

Local source changes only. It does not build or publish an ISO.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path.cwd()
BACKUP = ROOT / ".nullos-15-backup"

NEW_FILES = {
"kernel/desktop/shortcuts.h": r"""#ifndef NULLOS_DESKTOP_SHORTCUTS_H
#define NULLOS_DESKTOP_SHORTCUTS_H
#include <stdint.h>

#define DESKTOP_MOD_CTRL  0x01u
#define DESKTOP_MOD_ALT   0x02u
#define DESKTOP_MOD_SHIFT 0x04u

enum desktop_action {
    DESKTOP_ACTION_NONE = 0, DESKTOP_ACTION_COPY, DESKTOP_ACTION_CUT,
    DESKTOP_ACTION_PASTE, DESKTOP_ACTION_SELECT_ALL, DESKTOP_ACTION_UNDO,
    DESKTOP_ACTION_REDO, DESKTOP_ACTION_SAVE, DESKTOP_ACTION_OPEN,
    DESKTOP_ACTION_NEW, DESKTOP_ACTION_CLOSE, DESKTOP_ACTION_QUIT,
    DESKTOP_ACTION_FIND, DESKTOP_ACTION_PRINT, DESKTOP_ACTION_NEW_TAB,
    DESKTOP_ACTION_LOCK
};

enum desktop_action desktop_shortcut_resolve(uint8_t key, uint8_t modifiers);
#endif
""",
"kernel/desktop/shortcuts.c": r"""#include "shortcuts.h"

struct binding { uint8_t key, modifiers; enum desktop_action action; };
static const struct binding defaults[] = {
    {'a',DESKTOP_MOD_CTRL,DESKTOP_ACTION_SELECT_ALL},
    {'c',DESKTOP_MOD_CTRL,DESKTOP_ACTION_COPY},
    {'f',DESKTOP_MOD_CTRL,DESKTOP_ACTION_FIND},
    {'l',DESKTOP_MOD_CTRL,DESKTOP_ACTION_LOCK},
    {'n',DESKTOP_MOD_CTRL,DESKTOP_ACTION_NEW},
    {'o',DESKTOP_MOD_CTRL,DESKTOP_ACTION_OPEN},
    {'p',DESKTOP_MOD_CTRL,DESKTOP_ACTION_PRINT},
    {'q',DESKTOP_MOD_CTRL,DESKTOP_ACTION_QUIT},
    {'s',DESKTOP_MOD_CTRL,DESKTOP_ACTION_SAVE},
    {'t',DESKTOP_MOD_CTRL,DESKTOP_ACTION_NEW_TAB},
    {'v',DESKTOP_MOD_CTRL,DESKTOP_ACTION_PASTE},
    {'w',DESKTOP_MOD_CTRL,DESKTOP_ACTION_CLOSE},
    {'x',DESKTOP_MOD_CTRL,DESKTOP_ACTION_CUT},
    {'y',DESKTOP_MOD_CTRL,DESKTOP_ACTION_REDO},
    {'z',DESKTOP_MOD_CTRL,DESKTOP_ACTION_UNDO}
};

enum desktop_action desktop_shortcut_resolve(uint8_t key, uint8_t modifiers)
{
    if (key >= 'A' && key <= 'Z') key = (uint8_t)(key - 'A' + 'a');
    for (unsigned i=0; i<sizeof(defaults)/sizeof(defaults[0]); ++i)
        if (defaults[i].key == key && defaults[i].modifiers == modifiers)
            return defaults[i].action;
    return DESKTOP_ACTION_NONE;
}
""",
"kernel/desktop/desktop.h": r"""#ifndef NULLOS_DESKTOP_CONFIG_H
#define NULLOS_DESKTOP_CONFIG_H
#include <stdbool.h>
#include <stdint.h>

enum desktop_appbar_position {
    DESKTOP_APPBAR_FLOATING = 0, DESKTOP_APPBAR_LEFT = 1,
    DESKTOP_APPBAR_RIGHT = 2
};
struct desktop_config {
    uint8_t accent;              /* palette index: 0..15 */
    uint8_t terminal_opacity;    /* 20..100 */
    uint8_t appbar_position;
    uint8_t open_clicks;         /* 2 or 3 */
    bool clock_24h, show_seconds, show_date, show_username;
};
void desktop_config_defaults(struct desktop_config *out);
bool desktop_config_load(const char *profile, struct desktop_config *out);
bool desktop_config_save(const char *profile, const struct desktop_config *config);
#endif
""",
"kernel/desktop/desktop.c": r"""#include "desktop.h"
#include "../security/account.h"
#include "../fs/directory.h"

#define RECORD_SIZE 16u
static const uint8_t magic[8] = {'N','U','L','D','S','K','0','1'};

static bool path_for(char *out, const char *profile)
{
    if (!out || !account_valid_name(profile)) return false;
    const char a[]="/home/", b[]="/.config/desktop.conf";
    unsigned n=0;
    for (unsigned i=0;a[i];++i) out[n++]=a[i];
    for (unsigned i=0;profile[i];++i) {
        if (n>=sizeof(char)*96-32) return false;
        out[n++]=profile[i];
    }
    for (unsigned i=0;b[i];++i) out[n++]=b[i];
    out[n]=0;
    return true;
}
static bool valid(const struct desktop_config *c)
{
    return c && c->accent<=15 && c->terminal_opacity>=20 &&
        c->terminal_opacity<=100 && c->appbar_position<=2 &&
        (c->open_clicks==2 || c->open_clicks==3);
}
void desktop_config_defaults(struct desktop_config *out)
{
    if (!out) return;
    *out=(struct desktop_config){
        .accent=11,.terminal_opacity=90,.appbar_position=DESKTOP_APPBAR_FLOATING,
        .open_clicks=2,.clock_24h=true,.show_seconds=true,
        .show_date=true,.show_username=true
    };
}
bool desktop_config_load(const char *profile, struct desktop_config *out)
{
    char path[96]; uint8_t d[RECORD_SIZE]={0}; uint32_t n=0;
    if (!out || !path_for(path,profile) ||
        !nullfs_read_file(path,d,sizeof d,&n) || n!=sizeof d) return false;
    for(unsigned i=0;i<8;++i) if(d[i]!=magic[i]) return false;
    if(d[8]>15 || d[9]<20 || d[9]>100 || d[10]>2 ||
       (d[11]!=2 && d[11]!=3) || (d[12]&0xf0u) ||
       d[13] || d[14] || d[15]) return false;
    out->accent=d[8]; out->terminal_opacity=d[9];
    out->appbar_position=d[10]; out->open_clicks=d[11];
    out->clock_24h=(d[12]&1)!=0; out->show_seconds=(d[12]&2)!=0;
    out->show_date=(d[12]&4)!=0; out->show_username=(d[12]&8)!=0;
    return true;
}
bool desktop_config_save(const char *profile, const struct desktop_config *c)
{
    char path[96]; struct nullfs_entry e;
    if (!valid(c) || !path_for(path,profile)) return false;
    if (!nullfs_lookup(path,&e)) {
        /* The profile's .config directory is created during account setup. */
        return false;
    }
    if (e.type!=NULLFS_FILE) return false;
    uint8_t d[RECORD_SIZE]={0};
    for(unsigned i=0;i<8;++i) d[i]=magic[i];
    d[8]=c->accent; d[9]=c->terminal_opacity;
    d[10]=c->appbar_position; d[11]=c->open_clicks;
    d[12]=(c->clock_24h?1:0)|(c->show_seconds?2:0)|
          (c->show_date?4:0)|(c->show_username?8:0);
    if(!nullfs_write_file(path,d,sizeof d)) return false;
    struct desktop_config check;
    return desktop_config_load(profile,&check) &&
        check.accent==c->accent &&
        check.terminal_opacity==c->terminal_opacity &&
        check.appbar_position==c->appbar_position &&
        check.open_clicks==c->open_clicks &&
        check.clock_24h==c->clock_24h &&
        check.show_seconds==c->show_seconds &&
        check.show_date==c->show_date &&
        check.show_username==c->show_username;
}
"""
}

PATCHES = [
    ("kernel/fs/rootfs.c", '        "/root",\n',
     '        "/root",\n        "/profiles",\n'),
    ("kernel/fs/rootfs.c", """    /*
     * Initialize system identification.
     */""",
     """    /* Root-only profile registry. Homes remain individually owned. */
    unsigned profiles_mode = 0700, profiles_uid = 0;
    if (!nf_attr("/profiles", &profiles_mode, &profiles_uid, true))
        return false;

    /*
     * Initialize system identification.
     */"""),
    ("kernel/shell/shell.c", "static void unlocked_session(\n",
     """/* Profile chooser backed by the existing identity database. */
static bool choose_profile(struct vga_console *console, char *name)
{
    char choice[ACCOUNT_NAME_MAX + 1] = {0};
    if (identity_load() != ID_OK) {
        print_line(console, "Profile database unavailable.");
        return false;
    }
    unsigned count = identity_count(false);
    if (!count) {
        print_line(console, "No profiles registered.");
        return false;
    }
    print_line(console, "============== NULL OS ==============");
    print_line(console, "Select a profile:");
    for (unsigned i=0; i<count; ++i) {
        const struct identity_record *u=identity_at(false,i);
        if (!u) continue;
        char digits[12]; unsigned v=i+1,k=0;
        do { digits[k++]=(char)('0'+v%10); v/=10; } while(v && k<10);
        while(k) vga_putc(console,digits[--k]);
        vga_write(console,". "); print_line(console,u->name);
    }
    vga_write(console,"Profile number or username: ");
    if (!read_line(console,choice,sizeof choice,false) || !*choice)
        return false;
    unsigned selected=0; bool numeric=true;
    for(unsigned i=0;choice[i];++i) {
        if(choice[i]<'0'||choice[i]>'9') { numeric=false; break; }
        selected=selected*10u+(unsigned)(choice[i]-'0');
        if(selected>count) { numeric=false; break; }
    }
    if(numeric && selected) {
        const struct identity_record *u=identity_at(false,selected-1);
        if(!u) return false;
        copy_string(name,u->name); return true;
    }
    const struct identity_record *u=identity_find(false,choice);
    if(!u) { print_line(console,"Unknown profile."); return false; }
    copy_string(name,u->name); return true;
}

static void unlocked_session(
"""),
    ("kernel/shell/shell.c", """            vga_write(console,"Username: ");
            if (!read_line(console,name,ACCOUNT_NAME_MAX+1,false)) {
                print_line(console,"Authentication failed.");continue;
            }
            vga_write(console,"Password: ");""",
     """            if (!choose_profile(console, name)) {
                print_line(console, "Choose a valid profile to continue.");
                continue;
            }
            vga_write(console,"Password: ");""")
]

def apply():
    required = ["kernel/shell/shell.c", "kernel/fs/rootfs.c",
                "kernel/security/identity.h", "kernel/core/config.h"]
    for name in required:
        if not (ROOT/name).is_file():
            raise RuntimeError(f"Missing {name}; run at the NullOS repository root.")
    if BACKUP.exists():
        raise RuntimeError(f"{BACKUP} exists; inspect it or run --undo first.")
    manifest=[]
    BACKUP.mkdir()
    try:
        for path, old, new in PATCHES:
            p=ROOT/path
            source=p.read_text(encoding="utf-8")
            if new in source: continue
            if source.count(old)!=1:
                raise RuntimeError(f"{path}: patch anchor was not unique.")
            backup=BACKUP/(path.replace("/","__")+".bak")
            shutil.copy2(p,backup)
            p.write_text(source.replace(old,new),encoding="utf-8")
            manifest.append({"path":path,"backup":str(backup.relative_to(ROOT))})
        for path, content in NEW_FILES.items():
            p=ROOT/path
            p.parent.mkdir(parents=True,exist_ok=True)
            if p.exists(): raise RuntimeError(f"Refusing to overwrite {path}")
            p.write_text(content,encoding="utf-8")
            manifest.append({"path":path,"created":True})
        (BACKUP/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    except Exception:
        rollback(manifest)
        shutil.rmtree(BACKUP,ignore_errors=True)
        raise
    print("[ OK ] Profile picker wired to existing identity records.")
    print("[ OK ] /profiles created with root-only mode 0700 at boot.")
    print("[ OK ] Desktop configuration API and shortcut resolver added.")
    print("[ NOTE ] Ctrl bindings are a resolver foundation; a graphical desktop event loop must dispatch its actions.")
    print("[ NOTE ] Per-user home directories already exist; separate physical NullFS volumes are not implemented.")

def rollback(manifest):
    for item in reversed(manifest):
        p=ROOT/item["path"]
        if item.get("created"):
            if p.exists(): p.unlink()
        else:
            shutil.copy2(ROOT/item["backup"],p)

def undo():
    mf=BACKUP/"manifest.json"
    if not mf.is_file(): raise RuntimeError("No installer backup found.")
    rollback(json.loads(mf.read_text(encoding="utf-8")))
    shutil.rmtree(BACKUP)
    print("[ OK ] NullOS 15 source changes reversed.")

def check():
    for p in ("kernel/shell/shell.c","kernel/fs/rootfs.c",
              "kernel/security/identity.h","kernel/core/config.h"):
        if not (ROOT/p).is_file(): raise RuntimeError(f"Missing {p}")
    shell=(ROOT/"kernel/shell/shell.c").read_text(encoding="utf-8")
    if "identity_find(false,choice)" not in shell:
        raise RuntimeError("Unexpected shell source; expected NullOS 14.4 layout.")
    print("[ OK ] Existing account/identity services found.")
    print("[ OK ] NullOS 14.4 source layout recognized; no files changed.")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    g=ap.add_mutually_exclusive_group()
    g.add_argument("--check",action="store_true")
    g.add_argument("--undo",action="store_true")
    a=ap.parse_args()
    if a.check: check()
    elif a.undo: undo()
    else: apply()

if __name__=="__main__":
    try: main()
    except Exception as e:
        print(f"[ ERROR ] {e}",file=sys.stderr)
        raise SystemExit(1)

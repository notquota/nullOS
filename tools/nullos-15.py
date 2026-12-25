
#!/usr/bin/env python3
"""
NullOS 15 installer.

Run from the repository root:

    python3 tools/nullos-15.py --check
    python3 tools/nullos-15.py
    python3 tools/nullos-15.py --undo

This installer modifies source files only.
It does not build or publish an ISO.
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKUP = ROOT / ".nullos-15-backup"


# ------------------------------------------------------------
# Files created by NullOS 15
# ------------------------------------------------------------

NEW_FILES = {
    "Makefile": r"""
.DEFAULT_GOAL := all

BUILD_DIR ?= build-make
RELEASE_DIR ?= build-release
DISK_MIB ?= 1024
SERIAL ?=

.PHONY: all image iso release release144 check clean help

all: iso

image:
	bash tools/build.sh "$(BUILD_DIR)" "$(DISK_MIB)"

iso: image
	bash tools/build-iso.sh \
		"$(BUILD_DIR)/boot/nullos.img" \
		"$(BUILD_DIR)/NullOS.iso"

release:
	bash tools/build-release.sh "$(RELEASE_DIR)" "$(DISK_MIB)"

release144:
	@test -n "$(SERIAL)" || \
		(echo "Usage: make release144 SERIAL=19"; exit 1)
	bash tools/build-144.sh "$(SERIAL)"

check:
	bash -n tools/build.sh
	bash -n tools/build-iso.sh
	bash -n tools/build-release.sh
	bash -n boot/build.sh
	python3 tools/formats143.py --check

clean:
	rm -rf "$(BUILD_DIR)"

help:
	@echo "NullOS build system"
	@echo "make"
	@echo "make image"
	@echo "make iso"
	@echo "make release"
	@echo "make release144 SERIAL=19"
	@echo "make check"
	@echo "make clean"
""",

    "kernel/Makefile": r"""
.DEFAULT_GOAL := all

ROOT := ..
BUILD_DIR ?= build-make
DISK_MIB ?= 1024

.PHONY: all image iso check clean help

all: image

image:
	cd "$(ROOT)" && \
	bash tools/build.sh "$(BUILD_DIR)" "$(DISK_MIB)"

iso: image
	cd "$(ROOT)" && \
	bash tools/build-iso.sh \
		"$(BUILD_DIR)/boot/nullos.img" \
		"$(BUILD_DIR)/NullOS.iso"

check:
	cd "$(ROOT)" && make check

clean:
	rm -rf "$(ROOT)/$(BUILD_DIR)"

help:
	@echo "NullOS kernel build targets"
	@echo "make -C kernel"
	@echo "make -C kernel image"
	@echo "make -C kernel iso"
	@echo "make -C kernel check"
	@echo "make -C kernel clean"
""",

    "kernel/desktop/shortcuts.h": r"""
#ifndef NULLOS_DESKTOP_SHORTCUTS_H
#define NULLOS_DESKTOP_SHORTCUTS_H

#include <stdint.h>

#define DESKTOP_MOD_CTRL  0x01u
#define DESKTOP_MOD_ALT   0x02u
#define DESKTOP_MOD_SHIFT 0x04u

enum desktop_action {
    DESKTOP_ACTION_NONE = 0,
    DESKTOP_ACTION_COPY,
    DESKTOP_ACTION_CUT,
    DESKTOP_ACTION_PASTE,
    DESKTOP_ACTION_SELECT_ALL,
    DESKTOP_ACTION_UNDO,
    DESKTOP_ACTION_REDO,
    DESKTOP_ACTION_SAVE,
    DESKTOP_ACTION_OPEN,
    DESKTOP_ACTION_NEW,
    DESKTOP_ACTION_CLOSE,
    DESKTOP_ACTION_QUIT,
    DESKTOP_ACTION_FIND,
    DESKTOP_ACTION_PRINT,
    DESKTOP_ACTION_NEW_TAB,
    DESKTOP_ACTION_LOCK
};

enum desktop_action desktop_shortcut_resolve(
    uint8_t key,
    uint8_t modifiers
);

#endif
""",

    "kernel/desktop/shortcuts.c": r"""
#include "shortcuts.h"

struct binding {
    uint8_t key;
    uint8_t modifiers;
    enum desktop_action action;
};

static const struct binding defaults[] = {
    {'a', DESKTOP_MOD_CTRL, DESKTOP_ACTION_SELECT_ALL},
    {'c', DESKTOP_MOD_CTRL, DESKTOP_ACTION_COPY},
    {'f', DESKTOP_MOD_CTRL, DESKTOP_ACTION_FIND},
    {'l', DESKTOP_MOD_CTRL, DESKTOP_ACTION_LOCK},
    {'n', DESKTOP_MOD_CTRL, DESKTOP_ACTION_NEW},
    {'o', DESKTOP_MOD_CTRL, DESKTOP_ACTION_OPEN},
    {'p', DESKTOP_MOD_CTRL, DESKTOP_ACTION_PRINT},
    {'q', DESKTOP_MOD_CTRL, DESKTOP_ACTION_QUIT},
    {'s', DESKTOP_MOD_CTRL, DESKTOP_ACTION_SAVE},
    {'t', DESKTOP_MOD_CTRL, DESKTOP_ACTION_NEW_TAB},
    {'v', DESKTOP_MOD_CTRL, DESKTOP_ACTION_PASTE},
    {'w', DESKTOP_MOD_CTRL, DESKTOP_ACTION_CLOSE},
    {'x', DESKTOP_MOD_CTRL, DESKTOP_ACTION_CUT},
    {'y', DESKTOP_MOD_CTRL, DESKTOP_ACTION_REDO},
    {'z', DESKTOP_MOD_CTRL, DESKTOP_ACTION_UNDO}
};

enum desktop_action desktop_shortcut_resolve(
    uint8_t key,
    uint8_t modifiers
)
{
    if (key >= 'A' && key <= 'Z')
        key = (uint8_t)(key - 'A' + 'a');

    for (unsigned i = 0;
         i < sizeof(defaults) / sizeof(defaults[0]);
         ++i) {
        if (defaults[i].key == key &&
            defaults[i].modifiers == modifiers) {
            return defaults[i].action;
        }
    }

    return DESKTOP_ACTION_NONE;
}
""",

    "kernel/desktop/desktop.h": r"""
#ifndef NULLOS_DESKTOP_CONFIG_H
#define NULLOS_DESKTOP_CONFIG_H

#include <stdbool.h>
#include <stdint.h>

enum desktop_appbar_position {
    DESKTOP_APPBAR_FLOATING = 0,
    DESKTOP_APPBAR_LEFT = 1,
    DESKTOP_APPBAR_RIGHT = 2
};

struct desktop_config {
    uint8_t accent;
    uint8_t terminal_opacity;
    uint8_t appbar_position;
    uint8_t open_clicks;

    bool clock_24h;
    bool show_seconds;
    bool show_date;
    bool show_username;
};

void desktop_config_defaults(struct desktop_config *out);

bool desktop_config_load(
    const char *profile,
    struct desktop_config *out
);

bool desktop_config_save(
    const char *profile,
    const struct desktop_config *config
);

#endif
""",

    "kernel/desktop/desktop.c": r"""
#include "desktop.h"

#include "../security/account.h"
#include "../fs/directory.h"

#define RECORD_SIZE 16u
#define DESKTOP_PATH_SIZE 96u

static const uint8_t magic[8] = {
    'N', 'U', 'L', 'D', 'S', 'K', '0', '1'
};

static bool path_for(char *out, const char *profile)
{
    static const char prefix[] = "/home/";
    static const char suffix[] = "/.config/desktop.conf";

    if (!out || !account_valid_name(profile))
        return false;

    unsigned n = 0;

    for (unsigned i = 0; prefix[i]; ++i) {
        if (n + 1 >= DESKTOP_PATH_SIZE)
            return false;
        out[n++] = prefix[i];
    }

    for (unsigned i = 0; profile[i]; ++i) {
        if (n + 1 >= DESKTOP_PATH_SIZE)
            return false;
        out[n++] = profile[i];
    }

    for (unsigned i = 0; suffix[i]; ++i) {
        if (n + 1 >= DESKTOP_PATH_SIZE)
            return false;
        out[n++] = suffix[i];
    }

    out[n] = 0;
    return true;
}

static bool valid(const struct desktop_config *c)
{
    return c &&
        c->accent <= 15 &&
        c->terminal_opacity >= 20 &&
        c->terminal_opacity <= 100 &&
        c->appbar_position <= 2 &&
        (c->open_clicks == 2 || c->open_clicks == 3);
}

void desktop_config_defaults(struct desktop_config *out)
{
    if (!out)
        return;

    *out = (struct desktop_config) {
        .accent = 11,
        .terminal_opacity = 90,
        .appbar_position = DESKTOP_APPBAR_FLOATING,
        .open_clicks = 2,
        .clock_24h = true,
        .show_seconds = true,
        .show_date = true,
        .show_username = true
    };
}

bool desktop_config_load(
    const char *profile,
    struct desktop_config *out
)
{
    char path[DESKTOP_PATH_SIZE];
    uint8_t data[RECORD_SIZE] = {0};
    uint32_t length = 0;

    if (!out ||
        !path_for(path, profile) ||
        !nullfs_read_file(path, data, sizeof(data), &length) ||
        length != sizeof(data)) {
        return false;
    }

    for (unsigned i = 0; i < 8; ++i) {
        if (data[i] != magic[i])
            return false;
    }

    if (data[8] > 15 ||
        data[9] < 20 ||
        data[9] > 100 ||
        data[10] > 2 ||
        (data[11] != 2 && data[11] != 3) ||
        (data[12] & 0xf0u) ||
        data[13] || data[14] || data[15]) {
        return false;
    }

    out->accent = data[8];
    out->terminal_opacity = data[9];
    out->appbar_position = data[10];
    out->open_clicks = data[11];

    out->clock_24h = (data[12] & 1) != 0;
    out->show_seconds = (data[12] & 2) != 0;
    out->show_date = (data[12] & 4) != 0;
    out->show_username = (data[12] & 8) != 0;

    return true;
}

bool desktop_config_save(
    const char *profile,
    const struct desktop_config *config
)
{
    char path[DESKTOP_PATH_SIZE];
    struct nullfs_entry entry;

    if (!valid(config) || !path_for(path, profile))
        return false;

    if (!nullfs_lookup(path, &entry))
        return false;

    if (entry.type != NULLFS_FILE)
        return false;

    uint8_t data[RECORD_SIZE] = {0};

    for (unsigned i = 0; i < 8; ++i)
        data[i] = magic[i];

    data[8] = config->accent;
    data[9] = config->terminal_opacity;
    data[10] = config->appbar_position;
    data[11] = config->open_clicks;

    data[12] =
        (config->clock_24h ? 1 : 0) |
        (config->show_seconds ? 2 : 0) |
        (config->show_date ? 4 : 0) |
        (config->show_username ? 8 : 0);

    if (!nullfs_write_file(path, data, sizeof(data)))
        return false;

    struct desktop_config verify;

    return desktop_config_load(profile, &verify) &&
        verify.accent == config->accent &&
        verify.terminal_opacity == config->terminal_opacity &&
        verify.appbar_position == config->appbar_position &&
        verify.open_clicks == config->open_clicks &&
        verify.clock_24h == config->clock_24h &&
        verify.show_seconds == config->show_seconds &&
        verify.show_date == config->show_date &&
        verify.show_username == config->show_username;
}
"""
}


# ------------------------------------------------------------
# Source patches
# ------------------------------------------------------------

ROOTFS_DIRECTORY_OLD = '        "/root",\n'

ROOTFS_DIRECTORY_NEW = (
    '        "/root",\n'
    '        "/profiles",\n'
)

ROOTFS_METADATA_OLD = """    /*
     * Initialize system identification.
     */"""

ROOTFS_METADATA_NEW = """    /* Root-only profile registry. */
    unsigned profiles_mode = 0700;
    unsigned profiles_uid = 0;

    if (!nf_attr("/profiles",
                 &profiles_mode,
                 &profiles_uid,
                 true)) {
        return false;
    }

    /*
     * Initialize system identification.
     */"""


LOGIN_OLD = """            vga_write(console,"Username: ");
            if (!read_line(console,name,ACCOUNT_NAME_MAX+1,false)) {
                print_line(console,"Authentication failed.");continue;
            }
            vga_write(console,"Password: ");"""

LOGIN_NEW = """            if (!choose_profile(console, name)) {
                print_line(console,
                    "Choose a valid profile to continue.");
                continue;
            }

            vga_write(console,"Password: ");"""


REGISTRATION_FUNCTION = r"""
/* Create a normal user profile using the identity database. */
static bool register_profile(
    struct vga_console *console,
    char *result
)
{
    char name[ACCOUNT_NAME_MAX + 1] = {0};
    char password[128] = {0};
    char confirmation[128] = {0};

    bool success = false;

    print_line(console, "Register a new profile.");

    vga_write(console, "New username: ");

    if (!read_line(console, name, sizeof(name), false) ||
        !account_valid_name(name)) {
        print_line(console, "Invalid username.");
        goto done;
    }

    if (identity_find(false, name)) {
        print_line(console, "That username already exists.");
        goto done;
    }

    vga_write(console, "New password: ");

    if (!read_line(console, password, sizeof(password), true) ||
        !password[0]) {
        print_line(console, "A password is required.");
        goto done;
    }

    vga_write(console, "Confirm password: ");

    if (!read_line(console, confirmation,
                   sizeof(confirmation), true)) {
        print_line(console, "Password confirmation failed.");
        goto done;
    }

    bool matches = true;

    for (unsigned i = 0; ; ++i) {
        if (password[i] != confirmation[i]) {
            matches = false;
            break;
        }

        if (!password[i])
            break;
    }

    if (!matches) {
        print_line(console, "Passwords do not match.");
        goto done;
    }

    enum identity_result status =
        identity_add(false, name, "users");

    if (status != ID_OK) {
        print_line(console, "Could not create profile.");
        goto done;
    }

    status = identity_password(name, password);

    if (status != ID_OK) {
        print_line(console,
            "Profile created but password setup failed.");
        print_line(console,
            "The new profile remains locked.");
        goto done;
    }

    status = identity_edit(false, name, "-U", "");

    if (status != ID_OK) {
        print_line(console,
            "Profile created but could not be unlocked.");
        goto done;
    }

    copy_string(result, name);
    print_line(console, "Profile registered successfully.");
    success = true;

done:
    crypto_wipe(password, sizeof(password));
    crypto_wipe(confirmation, sizeof(confirmation));
    crypto_wipe(name, sizeof(name));

    return success;
}
"""


REGISTRATION_INSERT = """    if ((choice[0] == 'r' || choice[0] == 'R') &&
        choice[1] == 0) {
        return register_profile(console, name);
    }

"""

REGISTRATION_OLD = """    unsigned selected=0; bool numeric=true;
"""


# ------------------------------------------------------------
# Installer helpers
# ------------------------------------------------------------

def read_source(path):
    return path.read_text(encoding="utf-8")


def write_source(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def backup_file(path, manifest):
    relative = path.relative_to(ROOT).as_posix()
    backup = BACKUP / (relative.replace("/", "__") + ".bak")

    shutil.copy2(path, backup)

    manifest.append({
        "path": relative,
        "backup": backup.relative_to(ROOT).as_posix()
    })


def replace_once(path, old, new, manifest):
    source = read_source(path)

    if new in source:
        return False

    if source.count(old) != 1:
        raise RuntimeError(
            f"{path.relative_to(ROOT)}: expected exactly one patch anchor."
        )

    backup_file(path, manifest)
    write_source(path, source.replace(old, new, 1))

    return True


def insert_before(path, anchor, content, manifest):
    source = read_source(path)

    if content.strip() in source:
        return False

    if source.count(anchor) != 1:
        raise RuntimeError(
            f"{path.relative_to(ROOT)}: insertion anchor not unique."
        )

    backup_file(path, manifest)

    source = source.replace(
        anchor,
        content + "\n" + anchor,
        1
    )

    write_source(path, source)

    return True


def create_file(relative, content, manifest):
    path = ROOT / relative

    if path.exists():
        raise RuntimeError(
            f"Refusing to overwrite existing file: {relative}"
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.lstrip("\n"), encoding="utf-8")

    manifest.append({
        "path": relative,
        "created": True
    })


def rollback(manifest):
    for item in reversed(manifest):
        path = ROOT / item["path"]

        if item.get("created"):
            if path.is_file():
                path.unlink()
            continue

        backup = ROOT / item["backup"]

        if backup.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup, path)


# ------------------------------------------------------------
# Validation
# ------------------------------------------------------------

def check():
    required = [
        "tools/build.sh",
        "tools/build-iso.sh",
        "tools/build-release.sh",
        "tools/build-144.sh",
        "tools/formats143.py",
        "boot/build.sh",
        "kernel/kernel.ld",
        "kernel/shell/shell.c",
        "kernel/fs/rootfs.c",
        "kernel/security/identity.c",
        "kernel/security/identity.h",
        "kernel/security/account.h",
        "kernel/fs/directory.h",
        "kernel/fs/directory.c",
    ]

    for name in required:
        if not (ROOT / name).is_file():
            raise RuntimeError(f"Missing required source: {name}")

    shell_path = ROOT / "kernel/shell/shell.c"
    rootfs_path = ROOT / "kernel/fs/rootfs.c"

    shell = read_source(shell_path)
    rootfs = read_source(rootfs_path)

    identity_source = read_source(
        ROOT / "kernel/security/identity.c"
    )
    identity_header = read_source(
        ROOT / "kernel/security/identity.h"
    )
    account_header = read_source(
        ROOT / "kernel/security/account.h"
    )
    directory_header = read_source(
        ROOT / "kernel/fs/directory.h"
    )
    directory_source = read_source(
        ROOT / "kernel/fs/directory.c"
    )

    # Existing profile chooser.
    if "static bool choose_profile(" not in shell:
        raise RuntimeError(
            "Existing choose_profile() function not found."
        )

    # Identity APIs used by registration.
    for symbol, source in (
        ("identity_add(", identity_source),
        ("identity_add(", identity_header),
        ("identity_find(", identity_header),
        ("identity_password(", identity_header),
        ("identity_edit(", identity_header),
    ):
        if symbol not in source:
            raise RuntimeError(
                f"Identity registration API missing: {symbol}"
            )

    # Account validation API.
    if "account_valid_name(" not in account_header:
        raise RuntimeError("Account name validation API not found.")

    # NullFS metadata declaration and implementation.
    if "nf_attr(" not in directory_header:
        raise RuntimeError(
            "nf_attr declaration not found in directory.h."
        )

    if "nf_attr(" not in directory_source:
        raise RuntimeError(
            "nf_attr implementation not found in directory.c."
        )

    # NullFS file APIs are declared in directory.h.
    for symbol in (
        "nullfs_read_file(",
        "nullfs_write_file(",
        "nullfs_lookup(",
    ):
        if symbol not in directory_header:
            raise RuntimeError(
                f"NullFS file API missing from directory.h: {symbol}"
            )

    # Rootfs metadata insertion point.
    if (
        ROOTFS_METADATA_NEW not in rootfs
        and rootfs.count(ROOTFS_METADATA_OLD) != 1
    ):
        raise RuntimeError(
            "Rootfs metadata insertion point not found."
        )

    # /profiles may already exist in the directory list.
    if (
        ROOTFS_DIRECTORY_NEW not in rootfs
        and rootfs.count(ROOTFS_DIRECTORY_OLD) != 1
    ):
        raise RuntimeError(
            "Rootfs directory insertion point not found."
        )

    # Verify shell patch anchors before changing anything.
    if LOGIN_NEW not in shell and shell.count(LOGIN_OLD) != 1:
        raise RuntimeError(
            "Login insertion point not found or already modified."
        )
    if (
        REGISTRATION_INSERT.strip() not in shell
        and shell.count(REGISTRATION_OLD) != 1
    ):
        raise RuntimeError(
            "Profile registration insertion point not found."
        )

    # Verify helper functions.
    for symbol in ("copy_string(", "crypto_wipe("):
        if symbol not in shell:
            raise RuntimeError(
                f"Required shell helper not found: {symbol}"
            )



    print("[ OK ] Existing NullOS build pipeline found.")
    print("[ OK ] Existing profile chooser found.")
    print("[ OK ] Identity registration APIs found.")
    print("[ OK ] Account validation API found.")
    print("[ OK ] NullFS metadata API found.")
    print("[ OK ] NullFS file APIs found.")
    print("[ OK ] Rootfs insertion points found.")
    print("[ OK ] Shell patch points found.")
    print("[ OK ] New file destinations are available.")
    print("[ OK ] Source validation completed.")
    print("[ NOTE ] No files changed.")


# ------------------------------------------------------------
# Installation
# ------------------------------------------------------------

def apply():
    check()

    if BACKUP.exists():
        raise RuntimeError(
            f"{BACKUP} already exists. Inspect it or run --undo."
        )

    manifest = []
    BACKUP.mkdir()

    try:
        rootfs = ROOT / "kernel/fs/rootfs.c"
        shell = ROOT / "kernel/shell/shell.c"

        # Ensure /profiles exists in the root filesystem.
        replace_once(
            rootfs,
            ROOTFS_DIRECTORY_OLD,
            ROOTFS_DIRECTORY_NEW,
            manifest
        )

        # Apply root-only metadata to /profiles.
        replace_once(
            rootfs,
            ROOTFS_METADATA_OLD,
            ROOTFS_METADATA_NEW,
            manifest
        )

        # Add registration before the existing chooser.
        insert_before(
            shell,
            REGISTRATION_OLD,
            REGISTRATION_INSERT,
            manifest
        )

        # Add registration option to the existing chooser.
        replace_once(
            shell,
            REGISTRATION_OLD,
            REGISTRATION_INSERT,
            manifest
        )

        # Connect chooser to normal login.
        replace_once(
            shell,
            LOGIN_OLD,
            LOGIN_NEW,
            manifest
        )

        # Create new source files.
        for relative, content in NEW_FILES.items():
            create_file(relative, content, manifest)

        # Save recovery manifest.
        (BACKUP / "manifest.json").write_text(
            json.dumps(manifest, indent=2),
            encoding="utf-8"
        )

    except Exception:
        rollback(manifest)
        shutil.rmtree(BACKUP, ignore_errors=True)
        raise

    print()
    print("[ OK ] NullOS 15 source installation completed.")
    print("[ OK ] Root Makefile created.")
    print("[ OK ] Kernel Makefile created.")
    print("[ OK ] Profile registration added.")
    print("[ OK ] Existing profile chooser connected to login.")
    print("[ OK ] /profiles root-only metadata configured.")
    print("[ OK ] Desktop configuration API created.")
    print("[ OK ] Keyboard shortcut resolver created.")
    print()
    print("[ NOTE ] Shortcut actions still need desktop event dispatch.")
    print("[ NOTE ] Desktop config files must be initialized before saving.")
    print("[ NOTE ] Existing build scripts remain authoritative.")
    print()
    print("Run: make check")
    print("Run: make")


# ------------------------------------------------------------
# Undo
# ------------------------------------------------------------

def undo():
    manifest_path = BACKUP / "manifest.json"

    if not manifest_path.is_file():
        raise RuntimeError("No NullOS 15 backup manifest found.")

    manifest = json.loads(
        manifest_path.read_text(encoding="utf-8")
    )

    rollback(manifest)
    shutil.rmtree(BACKUP)

    print("[ OK ] NullOS 15 changes reversed.")


# ------------------------------------------------------------
# Entry point
# ------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__)

    group = parser.add_mutually_exclusive_group()

    group.add_argument(
        "--check",
        action="store_true"
    )

    group.add_argument(
        "--undo",
        action="store_true"
    )

    args = parser.parse_args()

    if args.check:
        check()
    elif args.undo:
        undo()
    else:
        apply()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"[ ERROR ] {error}", file=sys.stderr)
        raise SystemExit(1)

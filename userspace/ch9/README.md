# NullOS 9.1–9.8 | VirtualBox development build

## Setup

Start with the corrected, installed 8.13 sources in your x86-64 Linux
Codespace. Use the same compiler, OpenSSL, Git, Python, GNU tar and Debian
packaging tools. The installer tests a temporary tree before writing.
Builds require your original 7.13 signing key and matching public key.
Do not regenerate or distribute that key.

    python3 tools/nullos-9.py --check
    python3 tools/nullos-9.py
    bash tools/build-9.sh 8

Use a new number higher than every prior release. Substitute that number
in paths and commands. Extra .npkg paths may follow the number, including
all dependencies. The default catalog lists hello, lxutils, gitmini,
posix9 and a system ISO entry. It does not automatically republish old
packages. Treat the repository helper as trusted code: use only your own
locally built copy. Never run a helper downloaded from a package mirror.

Take a VM snapshot. Power down, keep the original NullFS VDI, mount the
new optical ISO once. Leave the existing 7.13 NAT localhost mapping in
place. Keep a separate COM1 bridge if you already use one. Stop the old
repository helper. Copy these files from build-9-8 to a common Windows
folder: NullOS-9.8.iso, NullRepo-8.py and NullPackages.bundle. In PowerShell:

    git --version
    py -3 .\NullRepo-8.py serve --git-bundle .\NullPackages.bundle

Add --nano if the host has GNU nano available on PATH or under Git for
Windows in usr/bin. No Git on the host? Run py -3 .\NullRepo-8.py for
the static signed package catalog instead. Git repository commands
require Git mode. The helper binds only to 127.0.0.1:4713.

## Inside NullOS (root)

    ast version
    ast net test
    git status
    git log
    git rev-parse HEAD
    git ls-files
    ast update
    ast install posix9
    ast verify posix9
    lx /apps/posix9/io9 --out /root/io9.txt
    cat /root/io9.txt
    lx /apps/posix9/pipe9
    lx /apps/posix9/tty9 --tty

Expect an exit status of zero, a verified new file, "fork + pipe + wait:
from child", and a green TTY prompt. Press one printable key within 30s.
Repeat the first lx command: --out must now refuse to overwrite the file.
For an already installed package use ast upgrade NAME, not ast install.
For the existing 8.13 local hash utility, install or retain gitmini, then:

    git hash-object /root/io9.txt

## Editor

    nano /root/notes.txt

This remains offline NullEdit, with Ctrl+O save and Ctrl+X exit, and works
without a helper. To use genuine GNU nano on the host, run the helper with
--nano added, then try:

    gnano /root/notes.txt

Type the host's one-time code in the guest. Only use non-sensitive ASCII
text (8 KiB or less). This explicitly shares the text with your host over
the existing unencrypted local NAT channel. Do not expose the relay to a
LAN or use it on an untrusted host. Names and paths are not transmitted.
Type YES in the host terminal. GNU nano opens a temporary, restricted
copy there. Save with Ctrl+S, exit Ctrl+X. Back in NullOS press Enter to
retrieve, review in NullEdit, then Ctrl+O to save to the VDI and Ctrl+X
to exit. Ctrl+Z undoes the imported edit before saving. One session per
helper startup; the code expires after 10 min, editor timeout 8 min. Esc
in the guest cancels retrieval, not an already running host editor.

## Updating packages without changing the ISO

For a userspace-only change (not kernel, drivers or boot code), in Codespaces:

    bash tools/release-9.sh 9 build-9-8/NullOS-9.8.iso

Supply prior extra packages and new packages as additional arguments.
This reuses the exact kernel ISO bytes and builds a new signed catalog and
Git bundle. For the local Git workflow, replace **only** the host's
NullPackages.bundle after the download is complete, leaving the existing
helper and VM running. Then:

    git fetch
    git status

Wait for "ready" and the new catalog number before continuing:

    ast update
    ast upgrade posix9
    ast verify posix9

If the old release remains, check the helper log. Fetch keeps the previous
verified in-memory copy on errors. Each generated bundle is a standalone
one-commit release, not the source repository's history. The chapter 9
updater does not automatically upgrade every package or run on login.
The old installer may replace package-owned files during an explicit
upgrade. It does not provide the Chapter 10 no-removals policy. Back up
important local data; never keep user documents inside /apps packages.

## Remote transport

For a real Git remote, commit the *contents* of build-9-8/https/ at the
root of a dedicated release branch. Include index.bin, all .bin and .blk
files even if ignored by your normal .gitignore. Do not use a source-only
branch. Do not publish keys, whole build trees, host scripts or the VDI.
Use a trusted, public, direct HTTPS Git endpoint, not a redirect:

    py -3 .\NullRepo-8.py serve --git-url https://example.org/releases.git --branch main

The host fetches a temporary bare repository without checkout. It verifies
the signed catalog and all package manifests and blocks before selecting a
commit. Git log and status describe this release repository, not a NullFS
working tree. Use a small trusted repo: Git may download its full history.
History text and commit IDs are informational, not signing authorities.

Alternatively, serve the contents of https/ as static files, then use:

    py -3 .\NullRepo-8.py serve --origin https://example.org/nullos/

Replace example URLs with real ones. Restart the helper for a changed
static HTTPS catalog. The 7.13 host TLS path checks certificates; the guest
verifies the signed metadata and data hashes. No TLS engine runs in the VM.
Artifacts exclude system.bin: this path publishes packages, not a boot
image. For kernel changes you still need a new build and reboot.

## Scope and tests

9.1: stat, fstat, lstat, limited newfstatat and open/openat on one named
snapshot. No arbitrary directory access. 9.2: 12 descriptors, dup/dup2,
seek and a new output grant (--out, direct /root/NAME, 16 KiB). Writes are
buffered until successful program exit. File creation and readback are not
a crash-atomic journal. 9.3: opt-in character input, VGA dimensions and
a subset of ANSI foreground color sequences. Not termios or curses.
9.4: small freestanding C API in c9.h, 32 KiB allocator, negative errno.
9.5: one child at a time, private page copies, shared descriptors, waitpid
via wait4, one 4 KiB nonblocking pipe, 512-byte reads/writes. No execve.
9.6–9.7: upstream GNU nano and Git run on the host, not native ports.
9.8: HTTPS publication and Git transport use the existing signed AST chain.
This is a development build for reviewed programs, not a sandbox for
arbitrary Linux executables. It is not a complete POSIX implementation.

    python3 tools/nullos-9.py --test
    python3 tools/nullos-9.py --undo build-backup-9-EXACTNAME

Undo only restores source files if unchanged. It cannot undo VDI changes,
an accepted serial, or a host release. The model tests exercise actual
kernel page table routines with mock physical memory and CPU transitions;
they do not boot your VM. Run the tests in VirtualBox as well.

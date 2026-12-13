# NullOS 8.10–8.13 | NullCompat preview

This is an add-on to NullOS 8.9, not a Linux kernel, chroot or VM.
Keep native programs on exec. Use lx only for known, reviewed Linux ABI
programs in locally verified packages. Signing proves which release you
accepted, not whether its code is safe. Do not run untrusted applications.

## Build and install

From the repository root in an x86-64 Linux Codespace (Python 3.9+, gcc,
GNU binutils, git, GNU tar, gzip, dpkg-deb, openssl and the 8.9 toolchain):

    python3 tools/nullos-813.py --check
    python3 tools/nullos-813.py
    bash tools/build-813.sh 7

Choose a fresh serial higher than your last signed catalog, replacing 7
everywhere. A new directory build-813-7 is required. Reuse the original
7.13 signing key; never publish it. This builds a separate 1 GiB image
for ISO creation; do not attach it in place of your working VDI. The
catalog contains hello, lxutils and gitmini by default. To keep older
packages in this catalog pass their .npkg paths (including dependencies)
after the serial. Existing installs keep their original receipts.

Back up the VM. Shut it down, change only the optical ISO. Put the new
ISO and NullRepo-7.py together on Windows, stop the old repository
service, and start the new one with py -3 .\\NullRepo-7.py. Keep the
existing 7.13 NAT and any separate Wi-Fi bridge settings. Boot from the ISO.

    ast version
    ast net test
    ast update
    ast install lxutils
    ast install gitmini
    ast verify lxutils
    ast verify gitmini
    lxinfo /apps/lxutils/lprobe
    lx /apps/lxutils/lprobe
    lx /apps/lxutils/nview --file /apps/lxutils/hello.txt
    lx /apps/gitmini/hash-object --file /apps/lxutils/hello.txt

Expected: 80x25, hello, and ce013625030ba8dba906f756967f9e9ca394464a,
all exit 0. The sample contains a trailing LF. Try the hash command with
the same filename but omit --file: it must fail to open (exit 3). Run
exec nread --file /apps/lxutils/hello.txt for the native regression.
Use ast upgrade NAME instead of install on later revisions. For source
rollback use the installer --undo with its printed backup name; this does
not roll back installed files, the VDI, or the highest accepted serial.

## 8.10 | Linux ABI

Linux x86-64 little-endian static PIE (ET_DYN), no interpreter, TLS,
shared libraries or relocations. Use the exact build flags in build.sh.
ELF compatibility checks are structural, not an instruction or syscall
audit. The stack has argc, argv, no environment and only AT_NULL.
Current x86-64 port uses the existing Ring 3 invalid-opcode trap for
SYSCALL when EFER.SCE is clear. Otherwise lx launch is unavailable.
This is slower than a hardware syscall entry path. Unknown calls return
-ENOSYS. Other invalid instructions remain faults. Native int 0x80
does not invoke native services from lx.

Supported subset: read, write, open, close, lseek, ioctl(TIOCGWINSZ),
sched_yield, getpid, exit, gettid, exit_group and openat(AT_FDCWD).
One explicit --file input snapshot of at most 1 MiB; must open its exact
argument spelling with O_RDONLY (optional O_CLOEXEC). No arbitrary paths,
stdin, terminal raw mode, networking, process creation or disk writes.
fd 3 only, 512-byte reads. Console writes limited to 256 bytes per call,
8192 total, sanitized as native output. The existing 300-tick budget
and 512 KiB executable limit apply. Root launch only.

## 8.11 | Selective host-side import

    python3 tools/npkg_import.py build-813-7/lxutils.deb build-813-7/probe.npkg \
        --name probe --revision 1 --member usr/bin/lprobe

Repeat --member for regular files; add --requires name:revision for
explicit NullOS dependencies. Debian ar data.tar and Arch .pkg.tar with
.PKGINFO are supported, plain or gz, xz, bz2, zst (install the matching
decompressor). Size limits: 64 MiB input, 128 MiB expanded tar, 16 files,
8 MiB combined. Selected files are flattened to unique leaf names. No
host extraction, links, hooks, postinstall scripts, upstream signature
validation or dependency conversion. Verify sources separately before
import or signing. Importing a binary does not make it runnable.

## 8.12 | Test boundary

    python3 tools/nullos-813.py --test
    python3 tools/test-813.py

The installer tests staged changes before writing. The standalone suite
runs only the included compiled Linux samples on Linux, checks the imported
payloads and compares Git IDs. It loads their actual ELFs in a C memory
model and replays their application logic via a register shim into the
real NullOS dispatcher. The model does not execute guest CPU instructions,
page tables, real interrupts or VirtualBox. Do the VM checks above too.

## 8.13 | Port groundwork

hash-object implements the unfiltered SHA-1 blob ID operation, not the Git
client. nview previews at most 20 rows with tabs and wrapping; it does not
save. nano remains the existing native NullEdit command. Neither sample
uses upstream project code. Full ports still need further OS interfaces.

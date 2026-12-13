# NullOS native SDK, 8.9 preview

Use the **NullOS** toolchain on x86-64 in Codespaces. Do not launch a guest
executable directly from a Linux shell: its interrupt ABI is different.

## Quick check (inside NullOS as root)

    elfinfo nread
    exec nread
    exec nread --file /etc/os-release
    exec nread --file /apps/pages/pages.dat
    elfinfo /bin/hello
    exec /bin/hello
    ps

The pages example requires the pages package. The original 8.5 demo
contains 393217 bytes, 768 line feeds and 197376 NULs; the last byte and
therefore the FNV-1a checksum vary by revision. The checksum is diagnostic,
not a security check. The 7.13 and 8.5 signed catalog checks are unchanged.

## Write a native app

Create a source file outside the kernel, e.g. greet.c:

    #include "null.h"

    int main(int argc, char **argv) {
        printf("Hello, %s!\n", argc > 1 ? argv[1] : "NullOS");
        return 0;
    }

Build from your repository root. The single-file SDK emits the application
under the fixed build name nread; use a fresh output directory. The public
package filename is whatever you copy it to. The embedded runtime provides
libnull.so. Do not put the library in the data package.

    bash userspace/native/native.sh build-greet/objects greet.c
    mkdir -p build-greet/files
    cp build-greet/objects/nread build-greet/files/greet
    python3 tools/npkg.py build greetings 1 build-greet/files build-greet/greetings.npkg
    python3 tools/npkg.py bundle 6 build-89/NullOS-8.9.iso build-greet/greetings.npkg

Choose a catalog number higher than any already used. The example assumes
the 8.5 demo reached sequence 5. Build on your original signing machine.
The new catalog contains only the archives you pass, the legacy hello data,
and the ISO entry. To retain other repository packages, also pass their
.npkg files, including all v2 dependencies. The existing installation
receipts do not disappear when the catalog changes. Stop the old relay and
run the generated trusted helper alongside the ISO on Windows. In NullOS:

    ast update
    ast install greetings
    ast verify greetings
    elfinfo /apps/greetings/greet
    exec /apps/greetings/greet Quota

## Application ABI

- Native ET_EXEC programs retain their existing absolute addresses.
  Native ET_DYN PIE programs and the kernel-bundled libnull.so are loaded
  into separate regions of each task. No instruction pages are writable.
  The eager linker uses DT_HASH, DT_SYMTAB, DT_STRTAB and x86-64 RELA
  JUMP_SLOT/GLOB_DAT function imports and mapped RELATIVE addresses.
  No TLS, DT_INIT, interpreters, arbitrary DSOs or Linux ABI. Runtime pages
  are private per process, not deduplicated physical pages.
- At entry RSP is 16-byte aligned; the initial stack contains argc, argv,
  a null pointer and empty envp / auxiliary vector. crt.S calls main.
  Use the supplied flags and null.h: this is not system libc. Formatting
  supports %% %s %c %x %u %d only. The per-process allocator is 64 KiB.
- exec is a synchronous, administrator-only launcher. Use trusted apps only.
  It accepts at most 12 argv entries including argv[0], split at spaces.
  --file PATH replaces all additional arguments with the path (including
  spaces) and grants a single read-only snapshot of up to 1 MiB. Without it
  the task gets no file. No host filesystem access. Syscall 5 returns the
  user virtual address of the snapshot or zero, not a kernel address.
  The snapshot header has a uint64 length followed by char path[256].
  open/read/close/lseek work against this snapshot only. File descriptors
  1/2 both write to the console; getpid returns the task identifier.
  No stdin, file writes, threads, fork or general POSIX conformance yet.
- exec takes an embedded nread, a /bin executable or a flat file inside
  a locally verified native package. It declines concurrent runnable tasks
  and gives a launch 300 user timer ticks before stopping it. The existing
  low-level spawn/run/kill/reap commands are unchanged at the shell.
  Full task isolation, failure recovery and sandbox policy are not audited.

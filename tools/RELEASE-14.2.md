# NullOS 14.2 (release serial 16 or later)

Run the supplied installer from the 14.1 checkout in Linux or Codespaces.
--check tests a temp copy. --build 16 installs and builds with your existing
local firmware and key. --show prints the patch. --undo reverses the source
patch if it still applies. Build outputs, published feeds and disks are separate.
For later builds use bash tools/build-142.sh NEW_SERIAL [additional.npkg ...].
Build-141 does not include the new NPy package.

The signed feed goes in the repository root updates/. The builder never pushes.
To use the GitHub feed, publish the generated index and all the matching
Null-*.bundle files together on main, then run ast update --plan and ast update.
Alternatively run the existing trusted Windows helper against the new
build-142-16/NullPackages.bundle and run ast update --helper in the VM.
Use the existing A/B VDI. Check ast boot status before the first manual
reboot from 14.1. Starting in 14.2, ast update requests a reboot after a
verified newer candidate and a successful disk flush. An interrupted update
can be retried with ast boot stage, which keeps reboot manual. Application
changes may commit before kernel staging. Keep the previous recovery ISO.

## Launching applications as administrator

    hello
    lprobe
    nview --file /apps/npy/demo.py
    python --version
    python /apps/npy/demo.py
    python -1 /apps/npy/demo.py
    python -2 /apps/npy/demo.py
    git hash-object /apps/npy/demo.py

Use sudo for each from an authorized regular user. Built-ins take precedence.
The launcher checks nread, /bin and unique package names /apps/PACKAGE/NAME.
Resolve duplicates with lx /apps/PACKAGE/NAME or exec /apps/PACKAGE/NAME.
The latter uses the NullOS ABI. lx requires a relocation-free x86-64 Linux
static PIE with the supported syscall subset. Existing limits include 512 KiB
per executable, a single explicit input file, 8192 output bytes and a time
budget. Git uses an installed /apps/git/git when one exists, otherwise the
existing gitmini hash and relay verbs. No desktop Git, Doom engine or game
data are bundled. Ordinary Windows and dynamically linked Linux programs
require additional runtime support.

## NPy

Two native executables in the signed npy package implement a small legacy
Python syntax subset. This is an independent interpreter, not CPython.
Default mode is -2. Both modes support print statements, comments, variables,
signed 64-bit integers, strings, basic arithmetic, comparisons, len, str, int,
if/else, while, and for over range or xrange with up to three arguments.
Mode 2 adds +=, -=, *=, /=, %=, // and numeric True/False. Use one statement
per line and indent blocks. Unsupported syntax includes imports, function and
class definitions, floats, collections, chained comparisons and multi-line
expressions. There is no standard library or interactive prompt. Unsupported
code can differ from Python or fail. The runner accepts one script up to
16 KiB, 512 nonempty lines, 64 variables, strings up to 127 bytes and
50,000 execution steps. A successful program prints Exit status: 0.

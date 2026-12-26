# NullOS Packaged files

Place NPKG version 2 files here before building. The release builder includes
these in the signed pkgstore. Launch an ELF member using its package name
or choose a member with --entry NAME. Dependencies must be installed.
For archive inputs, put the archive here and specify a regular executable
member in packages/entries.json, for example {"viewer.tar.xz":"bin/viewer"}.
The builder validates the archive, selects the member and signs both the
original archive and an NPKG copy of the selected member. No maintainer
scripts, links or automatic dependency installation. Existing ELF limits
apply. Only package inputs you intend to distribute should be placed here.

## Multiple executable entries

An archive may also name up to 16 regular executable members with distinct
basenames, for example in packages/entries.json

    {"tools.pkg.tar.zst":["usr/bin/view","usr/bin/probe"]}

Select by basename with `pkg run tools.pkg.tar.zst --entry view`. The default
is the first ELF by sorted basename. The included Debian example supports
`pkg run lxutils.deb --entry nview --file /apps/npy/demo.py`.

The archive and companion must each fit in 1 MiB. Each executable must fit
in 512 KiB. NullCompat accepts static x86-64 Linux PIE with up to 512 local
R_X86_64_RELATIVE fixups targeting writable memory. It has no Linux dynamic
linker, shared library search, or TLS runtime. Passing the build-time ELF
header check does not guarantee that an executable can launch.

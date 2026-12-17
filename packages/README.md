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

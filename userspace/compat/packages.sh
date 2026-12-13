#!/usr/bin/env bash
set -euo pipefail
out=${1:?provide output directory}
rev=${2:-1}
bash userspace/compat/build.sh "$out"
root="$out/deb"
mkdir -p "$root/DEBIAN" "$root/usr/bin" "$root/usr/share/lxutils"
cp "$out/lprobe" "$out/nview" "$root/usr/bin/"
printf 'hello\n' >"$root/usr/share/lxutils/hello.txt"
cat >"$root/DEBIAN/control" <<END
Package: lxutils
Version: 1.0-1
Architecture: amd64
Maintainer: NullOS <dev@example.invalid>
Description: Linux ABI probe for NullOS
END
chmod 0755 "$root/DEBIAN"
chmod 0644 "$root/DEBIAN/control"
dpkg-deb -Zgzip --root-owner-group --build "$root" "$out/lxutils.deb"
mkdir -p "$out/arch/usr/bin"
cp "$out/hash-object" "$out/arch/usr/bin/"
cat >"$out/arch/.PKGINFO" <<END
pkgname = gitmini
pkgbase = gitmini
pkgver = 1.0-1
pkgdesc = Read-only Git blob ID calculator
builddate = 1700000000
packager = NullOS
size = $(stat -c %s "$out/hash-object")
arch = x86_64
license = custom
END
tar -czf "$out/gitmini.pkg.tar.gz" -C "$out/arch" .PKGINFO usr/bin/hash-object
python3 tools/npkg_import.py "$out/lxutils.deb" "$out/lxutils.npkg" \
    --name lxutils --revision "$rev" --member usr/bin/lprobe --member usr/bin/nview --member usr/share/lxutils/hello.txt
python3 tools/npkg_import.py "$out/gitmini.pkg.tar.gz" "$out/gitmini.npkg" \
    --name gitmini --revision "$rev" --member usr/bin/hash-object

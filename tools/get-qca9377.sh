#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

mkdir -p build-vendor

tmp=$(mktemp -d build-vendor/fw.XXXXXX)

trap 'rm -rf "$tmp"' EXIT

pkg=firmware-atheros_20250410-2_all.deb

url=https://deb.debian.org/debian/pool/non-free-firmware/f/firmware-nonfree

sha=8387a45e9307052858185620ab30efebbf9660b072d6c8309673bf112e291f35

echo "[ GET ] Qualcomm Atheros firmware"

curl -fsSL --retry 3 \
    "$url/$pkg" \
    -o "$tmp/fw.deb"

echo "[ VERIFY ] SHA-256"

echo "$sha  $tmp/fw.deb" | sha256sum -c -

echo "[ EXTRACT ] Firmware package"

dpkg-deb -x \
    "$tmp/fw.deb" \
    "$tmp/tree"

dir=firmware/ath10k/QCA9377/hw1.0

src="$tmp/tree/usr/lib/$dir"

mkdir -p "$dir"

for f in firmware-6.bin board-2.bin; do

    test -s "$src/$f"

    install -m 644 \
        "$src/$f" \
        "$dir/$f"

    echo "[ OK ] Installed $f"

done

cp \
    "$tmp/tree/usr/share/doc/firmware-atheros/copyright" \
    "$dir/NOTICE"

echo
echo "[ OK ] QCA9377 firmware installed"
echo

sha256sum "$dir"/*.bin
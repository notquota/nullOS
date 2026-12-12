#!/usr/bin/env bash

set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)

cd "$root"

out=$(realpath -m "${1:-build-release}")
size=${2:-1024}

if [[ -e "$out" ]]; then
    echo "[FAILED] Build directory already exists."
    exit 1
fi

echo "[ BUILD ] NullOS release"
echo "[ BUILD ] Virtual disk: ${size} MiB"

# Build the kernel and bootable raw disk.

bash tools/build.sh "$out" "$size"

raw="$out/boot/nullos.img"
iso="$out/NullOS.iso"
vdi="$out/NullOS.vdi"

# Validate NullFS and generate the VDI.

python3 tools/make-vdi.py "$raw" "$vdi"

# Generate the bootable ISO.

bash tools/build-iso.sh "$raw" "$iso"

echo
echo "[ OK ] NullOS release completed"
echo
echo "Release files:"
echo

ls -lh "$iso" "$vdi"

echo
echo "ISO: $iso"
echo "VDI: $vdi"
#!/usr/bin/env bash
# Release for an existing VDI. No VDI creation, migration, flash or push.
set -euo pipefail
cd "$(dirname "$0")/.."
serial=${1:?usage: bash tools/build-12.sh NEW_SERIAL [extra.npkg ...]}
shift
[[ $serial =~ ^[1-9][0-9]{0,9}$ ]] && ((serial>=13 && serial<=4294967295)) || { echo 'Invalid release number'; exit 1; }
test -s "$HOME/.config/nullos/release713.pem" || { echo 'Original signing key missing. Do not generate a replacement.';exit 1; }
out=build-12-$serial
mkdir "$out"
export PYTHONDONTWRITEBYTECODE=1
bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
NULLOS_BUILD_SERIAL=$serial bash tools/build.sh "$out" 1024
bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-12.0.iso"
python3 tools/publish10.py "$serial" "$out/NullOS-12.0.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$@" | sed '/^Copy to Windows:/d'
python3 tools/branch10.py "$out/NullPackages.bundle"
echo "[ OK ] Local release only: $out/NullPackages.bundle"

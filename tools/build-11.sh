#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
serial=${1:?usage: bash tools/build-11.sh NEW_SERIAL [extra.npkg ...]}
shift
if ! [[ $serial =~ ^[1-9][0-9]{0,9}$ ]] || ((serial<2 || serial>4294967295)); then
    echo "Invalid release serial" >&2; exit 1
fi
test -f "$HOME/.config/nullos/release713.pem" || {
    echo "Missing your existing 7.13 signing key. Do not replace it." >&2; exit 1; }
out=build-11-$serial
mkdir "$out"
bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
NULLOS_BUILD_SERIAL=$serial bash tools/build.sh "$out" 1024
bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-11.0.iso"
python3 tools/publish10.py "$serial" "$out/NullOS-11.0.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$@"
python3 -B tools/disk11.py "$out"

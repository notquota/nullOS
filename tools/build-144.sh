#!/usr/bin/env bash
# Build a local signed NullOS ISO and release bundle.
set -euo pipefail
cd "$(dirname "$0")/.."

serial=${1:?usage: bash tools/build-144.sh NEW_SERIAL [extra.npkg ...]}
shift

[[ $serial =~ ^[1-9][0-9]{0,9}$ ]] &&
    ((serial >= 18 && serial <= 4294967295)) || {
        echo "Invalid release serial" >&2
        exit 1
    }

key="$HOME/.config/nullos/release713.pem"
test -s "$key" || {
    echo "Existing signing key missing: $key" >&2
    exit 1
}

out="build-144-$serial"
if [[ -e "$out" ]]; then
    echo "Build directory already exists: $out. Choose an unused serial." >&2
    exit 1
fi
python3 tools/formats143.py --check
mkdir "$out"

export PYTHONDONTWRITEBYTECODE=1

bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
bash userspace/npy/build.sh "$out" "$serial"
python3 tools/packages143.py "$out" "$serial"
python3 tools/formats143.py "$out" "$serial"
NULLOS_BUILD_SERIAL="$serial" bash tools/build.sh "$out" 1024
bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-14.4.iso"

python3 tools/publish144.py "$serial" "$out/NullOS-14.4.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$out/npy.npkg" "$out/pkgstore.npkg" "$out/formats.npkg" "$@"

python3 tools/feed141.py "$out/https"
echo "[ OK ] ISO: $out/NullOS-14.4.iso"
echo "[ OK ] Signed feed: updates/index and matching Null-*.bundle files"
echo "[ OK ] Local build only; nothing was published."

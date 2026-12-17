#!/usr/bin/env bash
# Build a local signed NullOS ISO and release bundle.
set -euo pipefail
cd "$(dirname "$0")/.."

serial=${1:?usage: bash tools/build-13.sh NEW_SERIAL [extra.npkg ...]}
shift

[[ $serial =~ ^[1-9][0-9]{0,9}$ ]] &&
    ((serial >= 13 && serial <= 4294967295)) || {
        echo "Invalid release serial" >&2
        exit 1
    }

key="$HOME/.config/nullos/release713.pem"
test -s "$key" || {
    echo "Existing signing key missing: $key" >&2
    exit 1
}

out="build-13-$serial"
if [[ -e "$out" ]]; then
    echo "Build directory already exists: $out. Choose an unused serial." >&2
    exit 1
fi
mkdir "$out"

export PYTHONDONTWRITEBYTECODE=1

bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
NULLOS_BUILD_SERIAL="$serial" bash tools/build.sh "$out" 1024
bash tools/build-iso.sh "$out/boot/nullos.img" "$out/NullOS-13.0.iso"

python3 tools/publish10.py "$serial" "$out/NullOS-13.0.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$@"

python3 tools/branch10.py "$out/NullPackages.bundle"

echo "[ OK ] ISO: $out/NullOS-13.0.iso"
echo "[ OK ] Signed release: $out/NullPackages.bundle"
echo "[ OK ] Local build only; nothing was published."
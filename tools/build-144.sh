#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

serial=${1:?usage: make SERIAL=19}
shift

[[ "$serial" =~ ^[1-9][0-9]{0,9}$ ]] &&
    ((serial >= 18 && serial <= 4294967295)) || {
        echo "[FAILED] Invalid release serial." >&2
        exit 1
    }

key="$HOME/.config/nullos/release713.pem"

test -s "$key" || {
    echo "[FAILED] Signing key missing: $key" >&2
    exit 1
}

out="build-144-$serial"

if [[ -e "$out" ]]; then
    echo "[FAILED] Build directory already exists: $out" >&2
    exit 1
fi

python3 tools/formats143.py --check

mkdir -p updates
mkdir "$out"

# The ISO is only a temporary input to the existing signed bundle format.
temporary_system="$out/.system-internal.iso"

cleanup() {
    rm -f "$temporary_system"
}

trap cleanup EXIT

export PYTHONDONTWRITEBYTECODE=1

echo "[ BUILD ] Userspace packages"

bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
bash userspace/npy/build.sh "$out" "$serial"

echo "[ BUILD ] Package store"

python3 tools/packages143.py "$out" "$serial"
python3 tools/formats143.py "$out" "$serial"

echo "[ BUILD ] NullOS kernel and disk"

NULLOS_BUILD_SERIAL="$serial" \
    bash tools/build.sh "$out" 1024

echo "[ PACKAGE ] Preparing signed system payload"

bash tools/build-iso.sh \
    "$out/boot/nullos.img" \
    "$temporary_system"

echo "[ PACKAGE ] Creating signed release catalog"

python3 tools/publish144.py \
    "$serial" \
    "$temporary_system" \
    "$out/lxutils.npkg" \
    "$out/gitmini.npkg" \
    "$out/posix9.npkg" \
    "$out/npy.npkg" \
    "$out/pkgstore.npkg" \
    "$out/formats.npkg" \
    "$@" 

echo "[ PACKAGE ] Generating update bundles"

python3 tools/feed141.py "$out/https"

# Do not retain the temporary ISO.
cleanup
trap - EXIT

echo
echo "[ OK ] Signed update bundles created."
echo "[ OK ] Update directory: updates/"
echo "[ OK ] Catalog: updates/index"
echo "[ OK ] No ISO retained."
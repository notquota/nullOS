#!/usr/bin/env bash
# Build new userspace packages against the unchanged Chapter 10 ISO.
# The currently running VM doesn't need to reattach the ISO.
set -euo pipefail
cd "$(dirname "$0")/.."
serial=${1:?usage: bash tools/release-10.sh NEW_SERIAL PREVIOUS_ISO [extra.npkg ...]}
image=${2:?give the exact 10.0 ISO that is already in use}
shift 2
[[ $serial =~ ^[1-9][0-9]{0,9}$ ]] && ((serial>=2 && serial<=4294967295)) || exit 1
test -f "$HOME/.config/nullos/release713.pem" || { echo "Original signing key required";exit 1; }
test -f "$image" || { echo "Missing ISO";exit 1; }
out=build-10-$serial
mkdir "$out"
cp -- "$image" "$out/NullOS-10.0.iso"
bash userspace/compat/packages.sh "$out" "$serial"
bash userspace/ch9/build.sh "$out" "$serial"
python3 tools/publish10.py "$serial" "$out/NullOS-10.0.iso" \
    "$out/lxutils.npkg" "$out/gitmini.npkg" "$out/posix9.npkg" "$@"
echo "Move only the new NullPackages.bundle to the host. Keep your old helper running."

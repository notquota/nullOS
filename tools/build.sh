#!/usr/bin/env bash

set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)

out=$(realpath -m "${1:-$root/build-ch6}")

size=${2:-1024}

mkdir -p "$out/boot"


# Protect existing installations.

if [[ -e "$out/boot/nullos.img" ]]; then

    echo "Refusing to overwrite an existing disk." >&2

    echo "Choose a new build directory." >&2

    exit 1

fi


# Temporary build workspace.

work=$(mktemp -d "$out/.build.XXXXXX")

trap 'rm -rf -- "$work"' EXIT

cd "$root"


# Compile the native demonstration application.

echo "[ BUILD ] Native application"

gcc -m64 \
    -c userspace/hello.S \
    -o "$work/hello.o"

ld -m elf_x86_64 \
    -T userspace/user.ld \
    "$work/hello.o" \
    -o "$work/hello.elf"


# Embed the executable into the kernel.

(
    cd "$work"

    objcopy \
        -I binary \
        -O elf64-x86-64 \
        -B i386:x86-64 \
        --rename-section \
        .data=.rodata,alloc,load,readonly,data,contents \
        hello.elf \
        hello_blob.o
)


echo "[ BUILD ] Native PIE + libnull.so"
bash userspace/native/native.sh "$work"
serial=${NULLOS_BUILD_SERIAL:-0}
[[ "$serial" =~ ^(0|[1-9][0-9]{0,9})$ ]] && ((serial<=4294967295)) || exit 1
objects=("$work/hello_blob.o" "$work/nread.blob.o" "$work/libnull.so.blob.o")


echo "[ BUILD ] Pinned BearSSL and X.509 trust roots"
python3 -B tools/tls12.py "$work"
python3 -B tools/roots12.py "$work"
# The virtual NIC does not depend on optional physical WLAN diagnostics.
qca=firmware/ath10k/QCA9377/hw1.0
radio=()
if [[ ! -s "$qca/firmware-6.bin" || ! -s "$qca/board-2.bin" ]]; then
    radio=(-DNULLOS_NO_QCA_BLOBS)
    echo "[ BUILD ] Ethernet enabled, optional QCA diagnostic blobs absent."
fi
# Compile all kernel C and assembly sources.

while IFS= read -r -d '' src; do

    echo "[ BUILD ] $src"

    obj="$work/${#objects[@]}.o"

    gcc \
        -I"$work/inc" -I"$work" \
        "${radio[@]}" "-DNULLOS_BUILD_SERIAL=${serial}u" \
        -std=c11 \
        -m64 \
        -Os \
        -ffreestanding \
        -fno-pie \
        -fno-stack-protector \
        -mno-red-zone \
        -mgeneral-regs-only \
        -Wall \
        -Wextra \
        -Werror \
        -c "$src" \
        -o "$obj"

    objects+=("$obj")

done < <(
    find kernel \
        -type f \
        \( -name '*.c' -o -name '*.S' \) \
        -print0 | sort -z
)


# Link the complete kernel.

echo "[ LINK ] NullOS kernel"

ld \
    -m elf_x86_64 \
    -z noexecstack \
    -T kernel/kernel.ld \
    "${objects[@]}" \
    "$work/libbear12.a" \
    -o "$work/kernel.elf"


# Generate raw kernel payload.

objcopy \
    -O binary \
    "$work/kernel.elf" \
    "$work/kernel.bin"


# Build bootloader and disk image.

echo "[ BUILD ] Bootloader and disk image"

bash boot/build.sh \
    "$work/boot" \
    "$work/kernel.bin" \
    "$size"


# Initialize the filesystem.

echo "[ FORMAT ] NullFS"

python3 tools/format-nullfs.py \
    "$work/boot/nullos.img"


# Publish completed build artifacts.

mv \
    "$work/kernel.elf" \
    "$work/kernel.bin" \
    "$work/hello.elf" \
    "$work/nread" "$work/libnull.so" \
    "$out/"

mv -n \
    "$work/boot/nullos.img" \
    "$out/boot/nullos.img"


echo

echo "NullOS build completed."

echo "Kernel: $out/kernel.bin"

echo "Disk: $out/boot/nullos.img"
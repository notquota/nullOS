#!/usr/bin/env bash
set -eu

out=$(realpath -m "${1:-build/boot}")
kernel=
disk_mib=${3:-1024}

case "$disk_mib" in
    ''|*[!0-9]*)
        echo "Disk size must be an integer (MiB)" >&2
        exit 1
        ;;
esac

if [ "$disk_mib" -lt 64 ] || [ "$disk_mib" -gt 1024 ]; then
    echo "Disk size must be 64 to 1024 MiB" >&2
    exit 1
fi

if [ "$#" -ge 2 ] && [ -n "$2" ]; then
    kernel=$(realpath -e "$2")
fi

mkdir -p "$out"
cd "$(dirname "$0")"

gcc -m64 -c sector.S \
    -o "$out/sector.o"

ld -m elf_x86_64 \
    -Ttext 0x7c00 \
    --oformat binary \
    "$out/sector.o" \
    -o "$out/sector.bin"

gcc -m64 -c entry.S \
    -o "$out/entry.o"

gcc -std=c11 -m64 -Os \
    -ffreestanding \
    -fno-pie \
    -fno-stack-protector \
    -mno-red-zone \
    -mgeneral-regs-only \
    -Wall -Wextra -Werror \
    -c main.c \
    -o "$out/main.o"

ld -m elf_x86_64 \
    -T stage2.ld \
    "$out/entry.o" \
    "$out/main.o" \
    -o "$out/stage2.elf"

objcopy -O binary \
    "$out/stage2.elf" \
    "$out/stage2.bin"

image=$(mktemp "$out/nullos.XXXXXX")
trap 'rm -f "$image"' EXIT

python3 - "$out" "$image" "$kernel" "$disk_mib" <<'PYTHON'
from pathlib import Path
import struct
import sys

out, image = map(Path, sys.argv[1:3])

kernel = sys.argv[3]
size = int(sys.argv[4]) * 1024 * 1024

sector = (out / "sector.bin").read_bytes()
stage2 = (out / "stage2.bin").read_bytes()

if len(sector) != 512 or sector[510:] != b"\x55\xaa":
    sys.exit("Invalid boot sector")

if len(stage2) > 32 * 512:
    sys.exit("Stage two exceeds 32 sectors")

with image.open("wb") as disk:
    disk.truncate(size)

    disk.write(sector)
    disk.write(stage2)

    if kernel:
        payload = Path(kernel).read_bytes()

        if not 1 <= len(payload) <= 48 * 1024 * 1024 - 512:
            sys.exit("Kernel exceeds reserved disk space")

        disk.seek(16 * 1024 * 1024)

        disk.write(struct.pack(
            "<4sIII",
            b"NSK1",
            len(payload),
            sum(payload) & 0xffffffff,
            0
        ))

        disk.seek(16 * 1024 * 1024 + 512)
        disk.write(payload)
PYTHON

mv "$image" "$out/nullos.img"
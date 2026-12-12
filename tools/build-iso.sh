#!/usr/bin/env bash

set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)

disk=$(realpath -e "${1:-build-ch6/boot/nullos.img}")

out=$(realpath -m \
    "${2:-$(dirname "$disk")/nullos.iso}")

tmp=$(mktemp -d)

trap 'rm -rf "$tmp"' EXIT

echo "[ BUILD ] NullOS ISO bootloader"

cd "$root/boot"

gcc -m64 \
    -c iso_sector.S \
    -o "$tmp/sector.o"

ld -m elf_x86_64 \
    -Ttext 0x7c00 \
    --oformat binary \
    "$tmp/sector.o" \
    -o "$tmp/sector.bin"

echo "[ OK ] ISO boot sector"

python3 - "$tmp/entry.S" <<'PYTHON'
from pathlib import Path
import sys

source = Path("entry.S").read_text()

changes = {
    "movl $32768, lba":
        "movl 0x4ff0, %eax\n"
        "    addl $9, %eax\n"
        "    movl %eax, lba",

    "movl $32769, lba":
        "movl 0x4ff0, %eax\n"
        "    addl $10, %eax\n"
        "    movl %eax, lba",

    "addl $511, %ecx":
        "addl $2047, %ecx",

    "shrl $9, %ecx":
        "shrl $11, %ecx",

    "shll $9, %eax":
        "shll $11, %eax",

    "cmpl $64, %eax":
        "cmpl $16, %eax",

    "movl $64, %eax":
        "movl $16, %eax",

    "shll $7, %ecx":
        "shll $9, %ecx",
}

for old, new in changes.items():
    if source.count(old) != 1:
        sys.exit(f"Unexpected boot/entry.S: {old}")

    source = source.replace(old, new, 1)

if "call e820_collect" not in source:
    key = "movl %eax, memory_limit"

    if source.count(key) != 1:
        sys.exit("Cannot locate memory initialization")

    source = source.replace(
        key,
        key +
        "\n    call e820_collect"
        "\n    jc memory_error",
        1
    )

if '.include "e820.S"' not in source:
    source = source.replace(
        ".section .note.GNU-stack",
        '.include "e820.S"\n\n'
        ".section .note.GNU-stack"
    )

Path(sys.argv[1]).write_text(source)
PYTHON

gcc -m64 \
    -c "$tmp/entry.S" \
    -o "$tmp/entry.o"

gcc -std=c11 \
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
    -c main.c \
    -o "$tmp/main.o"

ld -m elf_x86_64 \
    -T stage2.ld \
    "$tmp/entry.o" \
    "$tmp/main.o" \
    -o "$tmp/stage2.elf"

objcopy -O binary \
    "$tmp/stage2.elf" \
    "$tmp/stage2.bin"

echo "[ OK ] ISO stage two"

python3 "$root/tools/make-iso.py" \
    "$disk" \
    "$tmp/sector.bin" \
    "$tmp/stage2.bin" \
    "$out"

echo "[ OK ] ISO filesystem"
echo "[ OK ] El Torito boot catalog"
echo "[ OK ] NullOS ISO generated"

echo
echo "Image: $out"
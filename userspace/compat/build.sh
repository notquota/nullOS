#!/usr/bin/env bash
set -euo pipefail
out=${1:?provide output directory}
mkdir -p "$out"
src=$(dirname "$0")
gcc -m64 -c "$src/start.S" -o "$out/start.o"
for app in lprobe nview hash-object; do
    gcc -std=c11 -Os -ffreestanding -fno-builtin -fPIE -m64 -mno-red-zone \
        -fno-stack-protector -fcf-protection=none -mgeneral-regs-only \
        -fno-asynchronous-unwind-tables -fno-unwind-tables -Wall -Wextra -Werror \
        -c "$src/$app.c" -o "$out/$app.o"
    ld -m elf_x86_64 -pie --no-dynamic-linker --hash-style=sysv -z noexecstack \
        -z separate-code -z max-page-size=4096 --build-id=none -e _start \
        -o "$out/$app" "$out/start.o" "$out/$app.o"
done

#!/usr/bin/env bash
set -euo pipefail
out=${1:?output directory}
mkdir -p "$out"
src=userspace/ch9
gcc -m64 -c userspace/compat/start.S -o "$out/start9.o"
for unit in c9 io9 pipe9 tty9; do
    gcc -std=c11 -m64 -Os -ffreestanding -fno-builtin -fPIE -mgeneral-regs-only \
        -mno-red-zone -fno-stack-protector -fcf-protection=none -fno-asynchronous-unwind-tables \
        -fno-unwind-tables -Wall -Wextra -Werror -c "$src/$unit.c" -o "$out/$unit.o"
done
mkdir "$out/posix9"
for app in io9 pipe9 tty9; do
    ld -m elf_x86_64 -pie --no-dynamic-linker --hash-style=sysv -z noexecstack -z separate-code \
        -z max-page-size=4096 --build-id=none -e _start -o "$out/posix9/$app" \
        "$out/start9.o" "$out/c9.o" "$out/$app.o"
done
python3 tools/npkg.py build posix9 "${2:-1}" "$out/posix9" "$out/posix9.npkg"

#!/usr/bin/env bash
set -euo pipefail
out=${1:?output directory}
mkdir -p "$out/npy"
gcc -m64 -c userspace/compat/start.S -o "$out/nstart.o"
for mode in 1 2; do
    gcc -std=c11 -m64 -Os -ffreestanding -fno-builtin -fPIE -mgeneral-regs-only \
        -mno-red-zone -fno-stack-protector -fcf-protection=none -fno-asynchronous-unwind-tables \
        -fno-unwind-tables -fno-jump-tables -Wall -Wextra -Werror -DMODE="$mode" \
        -c userspace/npy/interpreter.c -o "$out/npy$mode.o"
    ld -m elf_x86_64 -pie --no-dynamic-linker --hash-style=sysv -z noexecstack -z separate-code \
        -z max-page-size=4096 --build-id=none -e _start -o "$out/npy/python$mode" \
        "$out/nstart.o" "$out/npy$mode.o"
done
cp userspace/npy/demo.py "$out/npy/demo.py"
python3 tools/npkg.py build npy "${2:-1}" "$out/npy" "$out/npy.npkg"

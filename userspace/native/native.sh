#!/usr/bin/env bash
set -euo pipefail
d=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1"
out=$(realpath "$1")
flags=(-std=c11 -m64 -Os -ffreestanding -fno-builtin -mgeneral-regs-only -fno-stack-protector -mno-red-zone -fcf-protection=none -fno-asynchronous-unwind-tables -fno-unwind-tables -Wall -Wextra -Werror)
link=(-m elf_x86_64 --hash-style=sysv -z noexecstack -z now -z separate-code -z max-page-size=4096 --build-id=none)
gcc "${flags[@]}" -fPIC -c "$d/libnull.c" -o "$out/null.o"
gcc "${flags[@]}" -fPIE -I"$d" -c "${2:-$d/nread.c}" -o "$out/app.o"
gcc -m64 -c "$d/crt.S" -o "$out/crt.o"
cd "$out"
ld "${link[@]}" -shared -Bsymbolic -z defs -soname libnull.so null.o -o libnull.so
ld "${link[@]}" -pie --no-dynamic-linker -e _start crt.o app.o -L. --no-as-needed -lnull -o nread
for f in nread libnull.so; do
  objcopy -I binary -O elf64-x86-64 -B i386:x86-64 \
    --rename-section .data=.rodata,alloc,load,readonly,data,contents "$f" "$f.blob.o"
done

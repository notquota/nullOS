.section .text.entry,"ax"
.code16

.global stage2_entry

stage2_entry:
    cli
    xorw %ax, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss
    movw $0x7c00, %sp

    movb %dl, drive
    cld
    sti

    movw $3, %ax
    int $0x10

    movw $1, chunk
    movl $32768, lba

    call read_disk

    movw $0x1000, %ax
    movw %ax, %es

    movl %es:0, %eax
    movl %es:4, %ecx
    movl %es:8, %edx
    movl %es:12, %ebx

    movl %eax, %edi
    orl %ecx, %edi
    orl %edx, %edi
    orl %ebx, %edi

    jz enter_long

    cmp $0x314b534e, %eax
    jne header_error

    testl %ebx, %ebx
    jnz header_error

    testl %ecx, %ecx
    jz header_error

    cmpl $50331136, %ecx
    ja header_error

    movl %ecx, length
    movl %edx, checksum

    addl $511, %ecx
    shrl $9, %ecx
    movl %ecx, remaining

    # Enable A20.
    inb $0x92, %al
    andb $0xfe, %al
    orb $2, %al
    outb %al, $0x92

    # Verify A20.
    cli

    movw $0xffff, %ax
    movw %ax, %es

    movb 0x500, %al
    movb %es:0x510, %ah

    movb $0, 0x500
    movb $0xff, %es:0x510

    cmpb $0xff, 0x500

    movb %ah, %es:0x510
    movb %al, 0x500

    je memory_error

    # Read the BIOS memory map.
    xorw %ax, %ax
    movw %ax, %es
    xorl %ebx, %ebx

check_map:
    movl $1, map_buffer+20

    movw $map_buffer, %di
    movl $0xe820, %eax
    movl $0x534d4150, %edx
    movl $24, %ecx

    sti
    int $0x15

    jc memory_error

    cmpl $0x534d4150, %eax
    jne memory_error

    cmpl $20, %ecx
    jb memory_error

    cmpl $1, map_buffer+16
    jne next_map

    cmpl $24, %ecx
    jb check_range

    testl $1, map_buffer+20
    jz next_map

check_range:
    cmpl $0, map_buffer+4
    jne next_map

    cmpl $0x200000, map_buffer
    ja next_map

    movl remaining, %eax
    shll $9, %eax
    addl $0x200000, %eax
    subl map_buffer, %eax

    cmpl $0, map_buffer+12
    jne memory_ok

    cmpl %eax, map_buffer+8
    jae memory_ok

next_map:
    testl %ebx, %ebx
    jnz check_map

    jmp memory_error

memory_ok:
    # Limit allocation to the first 1 GiB.
    movl $0x40000000, %eax

    cmpl $0, map_buffer+12
    jne save_limit

    movl map_buffer, %edx
    addl map_buffer+8, %edx

    jc save_limit
    cmpl %eax, %edx
    jae save_limit

    movl %edx, %eax

save_limit:
    movl %eax, memory_limit

    call e820_collect
    jc memory_error

    movl $32769, lba
    movl $0x200000, destination

load_chunk:
    movl remaining, %eax

    cmpl $64, %eax
    jbe have_chunk

    movl $64, %eax

have_chunk:
    movw %ax, chunk

    call read_disk

    cli
    lgdt gdt_pointer

    movl %cr0, %eax
    orl $1, %eax
    movl %eax, %cr0

    ljmpl $8, $copy32

.code32

copy32:
    movw $16, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss

    movl $0x10000, %esi
    movl destination, %edi

    movzwl chunk, %ecx
    shll $7, %ecx

    cld
    rep movsl

    movl %edi, destination

    ljmp $24, $leave32

.code16

leave32:
    movw $32, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss

    movl %cr0, %eax
    andl $0xfffffffe, %eax
    movl %eax, %cr0

    ljmp $0, $real_mode

real_mode:
    xorw %ax, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss

    sti

    movzwl chunk, %eax
    addl %eax, lba
    subl %eax, remaining

    jnz load_chunk

enter_long:
    cli
    cld

    xorw %ax, %ax
    movw %ax, %es

    movw $0x1000, %di
    movw $6144, %cx
    rep stosw

    movl $0x2003, 0x1000
    movl $0x3003, 0x2000

    movw $0x3000, %di
    movl $0x83, %eax
    movw $512, %cx

map_page:
    movl %eax, (%di)

    addl $0x200000, %eax
    addw $8, %di

    loop map_page

    lgdt gdt_pointer

    movl %cr4, %eax
    orl $0x20, %eax
    movl %eax, %cr4

    movl $0x1000, %eax
    movl %eax, %cr3

    movl $0xc0000080, %ecx
    rdmsr

    orl $0x100, %eax
    wrmsr

    movl %cr0, %eax
    orl $0x80000001, %eax
    movl %eax, %cr0

    ljmpl $40, $long_mode

read_disk:
    movb $3, retries

retry:
    movw chunk, %ax
    movw %ax, packet+2

    movw $packet, %si
    movb drive, %dl
    movw $0x4200, %ax

    sti
    int $0x13

    jnc read_ok

    decb retries
    jz disk_error

    xorw %ax, %ax
    movb drive, %dl

    int $0x13

    jmp retry

read_ok:
    ret

disk_error:
    movb $'D', %al
    jmp error

header_error:
    movb $'H', %al
    jmp error

memory_error:
    movb $'M', %al

error:
    movb $0x0e, %ah
    xorw %bx, %bx

    int $0x10

    cli

1:
    hlt
    jmp 1b

.code64

long_mode:
    movw $16, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss

    movq $0x7c00, %rsp

    movl length(%rip), %edi
    movl checksum(%rip), %esi
    movl memory_limit(%rip), %edx

    call boot_main

    cli

1:
    hlt
    jmp 1b

.balign 8

gdt:
    .quad 0
    .quad 0x00cf9a000000ffff
    .quad 0x00cf92000000ffff
    .quad 0x00009a000000ffff
    .quad 0x000092000000ffff
    .quad 0x00af9a000000ffff

gdt_pointer:
    .word gdt_pointer - gdt - 1
    .long gdt

.balign 4

packet:
    .byte 16, 0
    .word 1
    .word 0, 0x1000

lba:
    .quad 0

length:       .long 0
checksum:     .long 0
remaining:    .long 0
memory_limit: .long 0
destination:  .long 0
chunk:        .word 1
drive:        .byte 0
retries:      .byte 0

.balign 4

map_buffer:
    .space 24

.include "e820.S"

.section .note.GNU-stack,"",@progbits
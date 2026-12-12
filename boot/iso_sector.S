.code16
.section .text
.global _start

_start:
    jmp start

    .org 8

    .long 16

boot_lba:
    .long 0
    .long 0

    .org 64

start:
    ljmp $0, $real

real:
    cli

    xorw %ax, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss
    movw $0x7c00, %sp

    cld
    sti

    movb %dl, drive

    movl boot_lba, %eax
    testl %eax, %eax
    jz error

    movl %eax, 0x4ff0

    incl %eax
    movl %eax, packet+8

    movb $3, retries

retry:
    movw $8, packet+2

    movw $packet, %si
    movb drive, %dl
    movw $0x4200, %ax

    int $0x13

    jnc loaded

    decb retries
    jnz retry

error:
    movw $0x0e43, %ax
    xorw %bx, %bx

    int $0x10

    cli

1:
    hlt
    jmp 1b

loaded:
    movb drive, %dl

    ljmp $0, $0x8000

.balign 4

packet:
    .byte 16, 0
    .word 8
    .word 0x8000, 0
    .quad 0

drive:
    .byte 0

retries:
    .byte 0

.org 510
.word 0xaa55

.org 2048

.section .note.GNU-stack,"",@progbits
.code16
.section .text
.global _start

_start:
    ljmp $0, $start

start:
    cli

    xorw %ax, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss
    movw $0x7c00, %sp

    cld
    sti

    movb %dl, drive

    # Check BIOS EDD support.
    movw $0x4100, %ax
    movw $0x55aa, %bx

    int $0x13

    jc error
    cmpw $0xaa55, %bx
    jne error
    testw $1, %cx
    jz error

    # Load stage two.
    movw $packet, %si
    movb drive, %dl
    movw $0x4200, %ax

    int $0x13
    jc error

    movb drive, %dl
    ljmp $0, $0x8000

error:
    movw $0x0e45, %ax
    xorw %bx, %bx
    int $0x10

    cli

1:
    hlt
    jmp 1b

.balign 4

packet:
    .byte 16, 0
    .word 32
    .word 0x8000, 0
    .quad 1

drive:
    .byte 0

.org 510
.word 0xaa55
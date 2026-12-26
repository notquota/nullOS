.code16

.set MAP_BASE,    0x5000
.set MAP_ENTRIES, MAP_BASE + 16
.set MAP_LIMIT,   128
.set MAP_SCRATCH, MAP_ENTRIES + MAP_LIMIT * 24
.set MAP_MAGIC,   0x30323845

e820_collect:
    pushfw
    pushal
    pushw %ds
    pushw %es

    xorw %ax, %ax
    movw %ax, %ds
    movw %ax, %es

    # Initialize the memory map header.
    movl $0, MAP_BASE
    movl $0, MAP_BASE+4
    movl $1, MAP_BASE+8
    movl $0, MAP_BASE+12

    xorl %ebx, %ebx

.Lquery:
    movw $MAP_SCRATCH, %di
    movl $1, 20(%di)

    movl $0xe820, %eax
    movl $0x534d4150, %edx
    movl $24, %ecx

    pushw %ds
    pushw %es

    int $0x15

    popw %es
    popw %ds

    jc .Lend

    cmpl $0x534d4150, %eax
    jne .Lfail

    cmpl $20, %ecx
    je .Llegacy

    cmpl $24, %ecx
    jne .Lfail

    jmp .Lcopy

.Llegacy:
    # Older BIOS implementations return 20 bytes.
    movl $1, MAP_SCRATCH+20

.Lcopy:
    movw MAP_BASE+4, %ax

    cmpw $MAP_LIMIT, %ax
    jae .Lfail

    imulw $24, %ax, %di
    addw $MAP_ENTRIES, %di

    movw $MAP_SCRATCH, %si
    movw $12, %cx

    cld
    rep movsw

    incl MAP_BASE+4

    # EBX contains the BIOS continuation token.
    testl %ebx, %ebx
    jnz .Lquery

.Lend:
    cmpl $0, MAP_BASE+4
    je .Lfail

    # Publish the map only after discovery completes.
    movl $MAP_MAGIC, MAP_BASE

    popw %es
    popw %ds
    popal
    popfw

    clc
    ret

.Lfail:
    movl $0, MAP_BASE

    popw %es
    popw %ds
    popal
    popfw

    stc
    ret

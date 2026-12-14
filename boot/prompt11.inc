    # Two seconds to request a specific verified slot, once.
    sti
    movw $text11, %si
1:
    lodsb
    testb %al, %al
    jz 2f
    movb $0x0e, %ah
    xorw %bx, %bx
    int $0x10
    jmp 1b
2:
    movw 0x046c, %ax
    movw %ax, ticks11
3:
    movb $1, %ah
    int $0x16
    jz 4f
    xorw %ax, %ax
    int $0x16
    andb $0xdf, %al
    cmpb $65, %al
    je 5f
    cmpb $66, %al
    je 5f
4:
    movw 0x046c, %ax
    subw ticks11, %ax
    cmpw $37, %ax
    jb 3b
    jmp enter_long
5:
    movb %al, key11
    jmp enter_long
ticks11: .word 0
key11: .byte 0
text11: .asciz "NullOS 11: press A or B once, or wait for newest verified kernel."

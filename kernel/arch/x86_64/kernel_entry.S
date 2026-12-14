.section .text.entry,"ax"

.global kernel_entry

kernel_entry:
    .byte 0xeb,8
    .ascii "NULK0011"
    movq %rdx, boot_tag11(%rip)
    movq %rcx, boot_id11(%rip)

    cli
    cld

    # Switch from the temporary bootloader stack
    # to the dedicated kernel stack.
    lea kernel_stack_top(%rip), %rsp

    andq $-16, %rsp

    # Preserve boot arguments in RDI and RSI.
    call kernel_main

    # The kernel must never return.
1:
    cli
    hlt
    jmp 1b


.section .data,"aw"

.balign 16

.global boot_tag11, boot_id11
boot_tag11: .quad 0
boot_id11: .quad 0
kernel_stack:

    .zero 131072

kernel_stack_top:


.section .note.GNU-stack,"",@progbits
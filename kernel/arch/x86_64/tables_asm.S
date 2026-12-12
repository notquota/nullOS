.section .text
.code64

.global gdt_load
.type gdt_load, @function

gdt_load:
    lgdt (%rdi)

    # Reload data segment registers.
    movw $0x10, %ax
    movw %ax, %ds
    movw %ax, %es
    movw %ax, %ss

    xorw %ax, %ax
    movw %ax, %fs
    movw %ax, %gs

    # Reload the code segment register.
    pushq $0x08
    leaq 1f(%rip), %rax
    pushq %rax
    lretq

1:
    ret

.size gdt_load, . - gdt_load


.global unhandled_interrupt_entry
.type unhandled_interrupt_entry, @function

unhandled_interrupt_entry:
    cli
    cld

    # Align the stack before entering C.
    andq $-16, %rsp

    call cpu_unhandled_interrupt

1:
    hlt
    jmp 1b

.size unhandled_interrupt_entry, . - unhandled_interrupt_entry

.section .note.GNU-stack,"",@progbits
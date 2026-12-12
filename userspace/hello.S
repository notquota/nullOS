.global _start

.section .text

_start:

    # SYS_WRITE
    mov $1, %eax

    lea message(%rip), %rdi

    mov $message_end-message, %esi

    int $0x80

    # SYS_EXIT
    mov $4, %eax

    xor %edi, %edi

    int $0x80

halt:
    jmp halt


.section .rodata

message:
    .ascii "Hello from NullOS userspace!\n"

message_end:


.section .note.GNU-stack,"",@progbits
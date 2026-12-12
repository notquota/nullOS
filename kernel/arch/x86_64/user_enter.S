.section .text

.global user_mode_enter_asm
.type user_mode_enter_asm, @function

# Internal privilege-transition primitive.
#
# RDI = pointer to struct user_mode_frame.
#
# Do not invoke until user mappings, the kernel
# transition stack and interrupt paths are ready.

user_mode_enter_asm:
    cli

    # Construct the IRETQ frame.
    pushq 32(%rdi)    # SS
    pushq 24(%rdi)    # RSP
    pushq 16(%rdi)    # RFLAGS
    pushq  8(%rdi)    # CS
    pushq  0(%rdi)    # RIP

    # Clear general-purpose registers.
    xor %eax, %eax
    xor %ebx, %ebx
    xor %ecx, %ecx
    xor %edx, %edx

    xor %esi, %esi
    xor %edi, %edi
    xor %ebp, %ebp

    xor %r8d, %r8d
    xor %r9d, %r9d
    xor %r10d, %r10d
    xor %r11d, %r11d
    xor %r12d, %r12d
    xor %r13d, %r13d
    xor %r14d, %r14d
    xor %r15d, %r15d

    # Transition into Ring 3.
    iretq

.size user_mode_enter_asm, .-user_mode_enter_asm

.section .note.GNU-stack,"",@progbits
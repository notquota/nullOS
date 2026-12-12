.section .text,"ax"
.code64
.altmacro

.macro EXCEPTION n

.global nullos_exception_\n

nullos_exception_\n:

    cli

    .if (\n != 8) && (\n != 10) && (\n != 11) && (\n != 12) && (\n != 13) && (\n != 14) && (\n != 17) && (\n != 21) && (\n != 29) && (\n != 30)

        pushq $0

    .endif

    pushq $\n

    jmp exception_common

.endm


/* Generate exception handlers 0-31. */

.set vector, 0

.rept 32

    EXCEPTION %vector

    .set vector, vector + 1

.endr


/* Transfer exception information into C. */

exception_common:

    cld

    movq 0(%rsp), %rdi
    movq 8(%rsp), %rsi
    movq 16(%rsp), %rdx

    movq %cr2, %rcx

    movq 24(%rsp), %r8
    movq 32(%rsp), %r9

    andq $-16, %rsp

    call exception_dispatch

1:
    cli
    hlt
    jmp 1b


/* Exception handler address table. */

.section .rodata,"a"
.balign 8

.global nullos_exception_stubs

nullos_exception_stubs:

.macro STUB_ADDRESS n

    .quad nullos_exception_\n

.endm

.set vector, 0

.rept 32

    STUB_ADDRESS %vector

    .set vector, vector + 1

.endr

.section .note.GNU-stack,"",@progbits
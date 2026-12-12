.section .text

.global user_session_enter

user_session_enter:

    # Preserve the kernel's context.
    pushq %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15

    movq %rsp, user_boot_rsp(%rip)

    # Copy the userspace register frame.
    movq %rdi, %rsi

    subq $160, %rsp

    movq %rsp, %rdi

    movl $20, %ecx

    cld
    rep movsq

    jmp restore_frame


.global user_timer_stub

user_timer_stub:

    # Check the interrupted privilege level.
    testb $3, 8(%rsp)

    jz 1f

    # Dummy error code.
    pushq $0

    # Timer event.
    pushq $0

    jmp trap_common

1:
    # Preserve normal kernel timer processing.
    jmp *user_old_timer(%rip)


.global user_syscall_stub

user_syscall_stub:

    # Dummy error code.
    pushq $0

    # Syscall event.
    pushq $1

    jmp trap_common


# Generate CPU exception handlers.

.macro FAULT n

fault_\n:

    .if (\n==8)||(\n>=10 && \n<=14)||(\n==17)||(\n==21)||(\n==29)||(\n==30)

        # Hardware supplied an error code.
        testb $3, 16(%rsp)

        jz 1f

    .else

        # No hardware error code.
        testb $3, 8(%rsp)

        jz 1f

        pushq $0

    .endif

    # Encode CPU exception event.
    pushq $(32+\n)

    jmp trap_common

1:
    # Kernel fault: original exception handler.
    jmp *user_old_fault+8*\n(%rip)

.endm


.irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31

    FAULT \n

.endr


trap_common:

    # Save general-purpose registers.
    pushq %rax
    pushq %rbx
    pushq %rcx
    pushq %rdx

    pushq %rsi
    pushq %rdi
    pushq %rbp

    pushq %r8
    pushq %r9
    pushq %r10
    pushq %r11
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15

    # Retrieve event number.
    movq 120(%rsp), %rsi

    # Remove event and error-code slots.
    .set idx, 112

    .rept 15

        movq idx(%rsp), %rax

        movq %rax, idx+16(%rsp)

        .set idx, idx-8

    .endr

    addq $16, %rsp

    cld

    # Preserve normalized frame pointer.
    movq %rsp, %r12

    movq %rsp, %rdi

    # Align stack for C.
    andq $-16, %rsp

    call user_trap_dispatch

    testb %al, %al

    jz resume_kernel

    movq %r12, %rsp


restore_frame:

    popq %r15
    popq %r14
    popq %r13
    popq %r12

    popq %r11
    popq %r10
    popq %r9
    popq %r8

    popq %rbp
    popq %rdi
    popq %rsi

    popq %rdx
    popq %rcx
    popq %rbx
    popq %rax

    iretq


resume_kernel:

    # Kernel address space was restored
    # by the C dispatcher.
    movq user_boot_rsp(%rip), %rsp

    popq %r15
    popq %r14
    popq %r13
    popq %r12

    popq %rbx
    popq %rbp

    ret


.section .rodata

.align 8

.global user_fault_stubs

user_fault_stubs:

.macro PTR n

    .quad fault_\n

.endm

.irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31

    PTR \n

.endr


.section .data

.align 8

user_boot_rsp:

    .quad 0


.section .note.GNU-stack,"",@progbits
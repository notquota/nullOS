.section .text

.global context_switch
.type context_switch, @function

context_switch:
    # Save the previous thread.
    movq %rsp,  0(%rdi)
    movq %rbx,  8(%rdi)
    movq %rbp, 16(%rdi)
    movq %r12, 24(%rdi)
    movq %r13, 32(%rdi)
    movq %r14, 40(%rdi)
    movq %r15, 48(%rdi)

    # Restore the next thread.
    movq  8(%rsi), %rbx
    movq 16(%rsi), %rbp
    movq 24(%rsi), %r12
    movq 32(%rsi), %r13
    movq 40(%rsi), %r14
    movq 48(%rsi), %r15

    # Switch stacks.
    movq 0(%rsi), %rsp

    # Resume execution.
    ret

.size context_switch, .-context_switch

.section .note.GNU-stack,"",@progbits
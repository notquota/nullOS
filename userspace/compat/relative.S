/* Loader fixture. The pointer is unusable until the PIE has been rebased. */
.section .data
pointer: .quad message
.section .rodata
message: .asciz "relative"
.text
.global _start
_start:
    mov pointer(%rip),%rsi
    mov $1,%eax
    mov $1,%edi
    mov $8,%edx
    syscall
    xor %edi,%edi
    mov $60,%eax
    syscall
.section .note.GNU-stack,"",@progbits

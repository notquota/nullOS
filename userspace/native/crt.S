.section .text
.global _start
.type _start,@function
_start:
    xor %ebp,%ebp
    mov (%rsp),%rdi
    lea 8(%rsp),%rsi
    call main
    mov %eax,%edi
    call _exit@PLT
    ud2
.section .note.GNU-stack,"",@progbits

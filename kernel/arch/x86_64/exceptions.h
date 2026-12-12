#ifndef NULLOS_EXCEPTIONS_H
#define NULLOS_EXCEPTIONS_H

#include <stdint.h>

void exceptions_install(void);

_Noreturn void kernel_panic(
    const char *message
);

_Noreturn void exception_dispatch(
    uint64_t vector,
    uint64_t error,
    uint64_t rip,
    uint64_t cr2,
    uint64_t cs,
    uint64_t rflags
);

#endif
#ifndef NULLOS_USER_MODE_H
#define NULLOS_USER_MODE_H

#include <stdbool.h>
#include <stdint.h>

struct user_mode_frame {
    uint64_t rip;
    uint64_t cs;
    uint64_t rflags;
    uint64_t rsp;
    uint64_t ss;
};

bool user_mode_init(
    uintptr_t kernel_stack_top
);

bool user_mode_set_kernel_stack(
    uintptr_t kernel_stack_top
);

bool user_mode_ready(void);

bool user_mode_build_frame(
    uintptr_t rip,
    uintptr_t rsp,
    struct user_mode_frame *out
);

#endif
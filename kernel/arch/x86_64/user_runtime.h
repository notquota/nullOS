#ifndef NULLOS_USER_RUNTIME_H
#define NULLOS_USER_RUNTIME_H

#include "../../process/user_space.h"

struct user_runtime_config {

    struct user_phys_ops physical;

    unsigned timer_vector;

    void (*putc)(char);

    void (*timer_tick_eoi)(void);
};

bool user_runtime_init(
    const struct user_runtime_config *config
);

bool user_runtime_run(
    unsigned tick_budget
);

#endif
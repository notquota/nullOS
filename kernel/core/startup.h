#ifndef NULLOS_STARTUP_H
#define NULLOS_STARTUP_H

#include <stdbool.h>
#include <stddef.h>

#include "../drivers/vga.h"

struct startup_step {
    const char *name;
    bool (*run)(void);
};

void startup_run(
    struct vga_console *console,
    const struct startup_step *steps,
    size_t count
);

#endif
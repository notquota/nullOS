#ifndef NULLOS_SHELL_MEMORY_H
#define NULLOS_SHELL_MEMORY_H

#include <stdbool.h>

#include "../drivers/vga.h"

bool memory_command(
    struct vga_console *console,
    const char *line
);

#endif
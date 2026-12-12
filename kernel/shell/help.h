#ifndef NULLOS_SHELL_HELP_H
#define NULLOS_SHELL_HELP_H

#include "../drivers/vga.h"

void shell_help(
    struct vga_console *console,
    const char *filter
);

#endif
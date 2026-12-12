#ifndef NULLOS_SHELL_H
#define NULLOS_SHELL_H

#include "../drivers/vga.h"

_Noreturn void shell_run(struct vga_console *console);

#endif
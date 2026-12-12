#ifndef NULLOS_USER_BRIDGE_H
#define NULLOS_USER_BRIDGE_H

#include "commands.h"

bool user_shell_command(
    struct vga_console *console,
    const char *command,
    const char *argument
);

bool user_install_demo(void);

#endif
#ifndef NULLOS_COMMANDS_H
#define NULLOS_COMMANDS_H

#include "../drivers/vga.h"
#include "../core/config.h"
#include "../fs/directory.h"

#define SHELL_PATH_CAPACITY \
    (NULLFS_PATH_DEPTH * (NULLFS_NAME_MAX + 1u) + 1u)

#define SHELL_LINE_CAPACITY 256u

typedef bool (*shell_input_fn)(
    struct vga_console *,
    char *,
    unsigned,
    bool
);

bool commands_execute(
    struct vga_console *console,
    char cwd[SHELL_PATH_CAPACITY],
    char *line,
    const char *username,
    struct system_config *cfg,
    shell_input_fn input
);

#endif
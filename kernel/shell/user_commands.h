#ifndef NULLOS_USER_COMMANDS_H
#define NULLOS_USER_COMMANDS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

struct user_command_io {

    void (*print)(const char *);

    /*
     * Return a borrowed, immutable executable
     * file from the filesystem.
     */
    bool (*open_image)(
        const char *,
        const void **,
        size_t *
    );

    void (*close_image)(const void *);

    /*
     * Execute a bounded userspace session.
     */
    bool (*run_session)(unsigned);
};

/*
 * argv includes the command name.
 *
 * root must come from the authenticated shell,
 * not from a user-provided command argument.
 */
bool user_command(
    const struct user_command_io *,
    bool root,
    int argc,
    const char *const argv[]
);

#endif
#include "user_commands.h"
#include "../process/user_task.h"

static bool eq(
    const char *a,
    const char *b
)
{
    while (*a && *a == *b) {
        a++;
        b++;
    }

    return *a == *b;
}

static bool number(
    const char *s,
    uint64_t *out
)
{
    uint64_t value = 0;

    if (!*s)
        return false;

    while (*s) {
        if (*s < '0' || *s > '9')
            return false;

        unsigned digit = (unsigned)(*s++ - '0');

        if (value > (UINT64_MAX - digit) / 10)
            return false;

        value = value * 10 + digit;
    }

    if (!value)
        return false;

    *out = value;

    return true;
}

static void print_number(
    const struct user_command_io *io,
    uint64_t value
)
{
    char buffer[21];

    size_t i = 20;

    buffer[i] = 0;

    do {
        buffer[--i] =
            (char)('0' + value % 10);

        value /= 10;

    } while (value);

    io->print(buffer + i);
}

static const char *state(
    enum user_task_state s
)
{
    switch (s) {
        case USER_READY:
            return "ready";

        case USER_RUNNING:
            return "running";

        case USER_EXITED:
            return "exited";

        default:
            return "unknown";
    }
}

bool user_command(
    const struct user_command_io *io,
    bool root,
    int argc,
    const char *const argv[]
)
{
    if (!io ||
        !io->print ||
        argc < 1 ||
        !argv ||
        !argv[0]) {

        return false;
    }

    const char *cmd = argv[0];

    bool list = eq(cmd, "ps");
    bool spawn = eq(cmd, "spawn");
    bool run = eq(cmd, "run");
    bool stop = eq(cmd, "kill");
    bool reap = eq(cmd, "reap");

    if (!list &&
        !spawn &&
        !run &&
        !stop &&
        !reap) {

        return false;
    }

    if (!root) {
        io->print("Permission denied\n");

        return true;
    }

    /*
     * Process listing.
     */
    if (list && argc == 1) {
        struct user_task_info items[USER_TASK_MAX];

        size_t count = user_task_snapshot(
            items,
            USER_TASK_MAX
        );

        io->print("UTID STATE NAME\n");

        for (size_t i = 0; i < count; i++) {
            print_number(io, items[i].id);

            io->print(" ");

            io->print(state(items[i].state));

            io->print(" ");

            io->print(items[i].name);

            io->print("\n");
        }
    }

    /*
     * Load an executable.
     */
    else if (
        spawn &&
        argc == 2 &&
        io->open_image &&
        io->close_image
    ) {
        const void *data = 0;

        size_t size = 0;

        uint64_t id;

        if (!io->open_image(
                argv[1],
                &data,
                &size
            )) {

            io->print("Cannot open executable\n");

            return true;
        }

        bool ok = user_task_spawn(
            argv[1],
            data,
            size,
            &id
        );

        io->close_image(data);

        if (ok) {
            io->print("Created UTID ");

            print_number(io, id);

            io->print("\n");
        } else {
            io->print("Cannot load executable\n");
        }
    }

    /*
     * Run executable tasks.
     */
    else if (
        run &&
        argc == 1 &&
        io->run_session
    ) {
        if (!io->run_session(100))
            io->print("No runnable user tasks\n");
    }

    /*
     * Terminate or release a task.
     */
    else if ((stop || reap) && argc == 2) {
        uint64_t id;

        if (!number(argv[1], &id) ||
            !(stop
                ? user_task_stop(id)
                : user_task_reap(id))) {

            io->print("Invalid task or state\n");
        }
    }

    else {
        io->print(
            "Usage: ps | spawn PATH | run | "
            "kill UTID | reap UTID\n"
        );
    }

    return true;
}
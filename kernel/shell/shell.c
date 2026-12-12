#include "shell.h"
#include "commands.h"
#include "memory.h"

#include "../mm/heap.h"
#include "../drivers/legacy.h"
#include "../security/account.h"
#include "../security/crypto.h"
#include "../core/config.h"

static void print_line(
    struct vga_console *console,
    const char *text
)
{
    vga_write(console, text);
    vga_putc(console, '\n');
}

static char read_key(void)
{
    char c;

    for (;;) {
        __asm__ volatile ("cli" ::: "memory");

        if (keyboard_pop(&c)) {
            __asm__ volatile ("sti" ::: "memory");
            return c;
        }

        __asm__ volatile ("sti; hlt" ::: "memory");
    }
}

static void erase_character(struct vga_console *console)
{
    if (console->column) {
        --console->column;
    } else if (console->row) {
        --console->row;
        console->column = 79;
    } else {
        return;
    }

    unsigned row = console->row;
    unsigned column = console->column;

    volatile uint16_t *vga =
        (volatile uint16_t *)0xb8000;

    vga[row * 80 + column] =
        ((uint16_t)console->color << 8) | ' ';
}

static void copy_string(char *out, const char *in)
{
    while ((*out++ = *in++)) {
    }
}

static bool read_line(
    struct vga_console *console,
    char *buffer,
    unsigned capacity,
    bool hidden
)
{
    unsigned length = 0;
    bool overflow = false;

    crypto_wipe(buffer, capacity);

    for (;;) {
        char c = read_key();

        if (c == '\n') {
            vga_putc(console, '\n');
            return !overflow;
        }

        if (c == '\b') {
            if (length) {
                buffer[--length] = 0;

                if (!hidden)
                    erase_character(console);
            }

        } else if (c >= 32 && c <= 126) {
            if (length + 1 >= capacity) {
                overflow = true;
            } else {
                buffer[length++] = c;

                if (!hidden)
                    vga_putc(console, c);
            }
        }
    }
}

static void status_ok(
    struct vga_console *console,
    const char *message
)
{
    vga_write(console, "[  ");

    vga_set_color(
        console,
        VGA_LIGHT_GREEN,
        VGA_BLACK
    );

    vga_write(console, "OK");

    vga_set_color(
        console,
        VGA_LIGHT_GREY,
        VGA_BLACK
    );

    vga_write(console, "  ] ");

    print_line(console, message);
}

static void unlocked_session(
    struct vga_console *console,
    char name[ACCOUNT_NAME_MAX + 1]
)
{
    char password[ACCOUNT_PASSWORD_MAX + 1];
    char confirm[ACCOUNT_PASSWORD_MAX + 1];

    for (;;) {
        enum account_state state = account_status();

        if (state == ACCOUNT_INVALID) {
            print_line(
                console,
                "Invalid account record. Access refused."
            );

            for (;;)
                __asm__ volatile ("hlt");
        }

        if (state == ACCOUNT_PENDING) {
            print_line(console, "System configuration required.");
            print_line(console, "Current identity: nullos");

            vga_write(console, "Root Username [root]: ");

            if (!read_line(
                console,
                name,
                ACCOUNT_NAME_MAX + 1,
                false
            )) {
                print_line(console, "Username too long.");
                continue;
            }

            if (!*name)
                copy_string(name, "root");

            if (!account_valid_name(name)) {
                print_line(console, "Invalid or reserved username.");
                continue;
            }

            print_line(
                console,
                "Blank password: isolated VM testing only."
            );

            vga_write(console, "Root Password: ");

            bool first = read_line(
                console,
                password,
                sizeof(password),
                true
            );

            vga_write(console, "Confirm Password: ");

            bool second = read_line(
                console,
                confirm,
                sizeof(confirm),
                true
            );

            bool match =
                first &&
                second &&
                crypto_equal(
                    (uint8_t *)password,
                    (uint8_t *)confirm,
                    sizeof(password)
                );

            enum account_result result =
                ACCOUNT_BAD_PASSWORD;

            if (match)
                result = account_create_root(name, password);

            crypto_wipe(password, sizeof(password));
            crypto_wipe(confirm, sizeof(confirm));

            if (!match) {
                print_line(
                    console,
                    "Passwords differ or exceed 64 characters."
                );

                continue;
            }

            if (result == ACCOUNT_OK) {
                status_ok(console, "Root account configured.");
                status_ok(console, "Session initialized.");
                return;
            }

            if (result == ACCOUNT_NO_ENTROPY) {
                print_line(
                    console,
                    "Hardware randomness unavailable."
                );
            } else {
                print_line(console, "Account creation failed.");
            }

        } else {
            if (!account_root_name(name)) {
                print_line(
                    console,
                    "Account read failed. Access refused."
                );

                for (;;)
                    __asm__ volatile ("hlt");
            }

            vga_write(console, "Username: ");
            print_line(console, name);

            vga_write(console, "Password: ");

            bool valid = read_line(
                console,
                password,
                sizeof(password),
                true
            );

            bool ok =
                valid &&
                account_authenticate_root(name, password);

            crypto_wipe(password, sizeof(password));

            if (ok) {
                status_ok(console, "Session initialized.");
                return;
            }

            print_line(console, "Authentication failed.");
        }
    }
}

static bool command_is(
    const char *line,
    const char *command
)
{
    while (*line == ' ')
        ++line;

    while (*command) {
        if (*command == ' ') {
            if (*line != ' ')
                return false;

            while (*line == ' ')
                ++line;

            ++command;

        } else {
            if (*line != *command)
                return false;

            ++line;
            ++command;
        }
    }

    while (*line == ' ')
        ++line;

    return *line == 0;
}

static bool update_account(
    struct vga_console *console,
    char name[ACCOUNT_NAME_MAX + 1],
    bool rename
)
{
    char current[ACCOUNT_PASSWORD_MAX + 1] = {0};
    char next[ACCOUNT_PASSWORD_MAX + 1] = {0};
    char confirm[ACCOUNT_PASSWORD_MAX + 1] = {0};

    char new_name[ACCOUNT_NAME_MAX + 1] = {0};

    bool active = true;

    copy_string(new_name, name);

    if (rename) {
        vga_write(console, "New Root Username: ");

        if (
            !read_line(
                console,
                new_name,
                sizeof(new_name),
                false
            ) ||
            !account_valid_name(new_name)
        ) {
            print_line(console, "Invalid or reserved username.");
            goto done;
        }
    }

    vga_write(console, "Current Password: ");

    if (!read_line(
        console,
        current,
        sizeof(current),
        true
    )) {
        print_line(console, "Password too long.");
        goto done;
    }

    if (rename) {
        copy_string(next, current);

    } else {
        print_line(
            console,
            "Blank password: isolated VM testing only."
        );

        vga_write(console, "New Password: ");

        bool first = read_line(
            console,
            next,
            sizeof(next),
            true
        );

        vga_write(console, "Confirm Password: ");

        bool second = read_line(
            console,
            confirm,
            sizeof(confirm),
            true
        );

        if (
            !first ||
            !second ||
            !crypto_equal(
                (uint8_t *)next,
                (uint8_t *)confirm,
                sizeof(next)
            )
        ) {
            print_line(
                console,
                "Passwords differ or exceed 64 characters."
            );

            goto done;
        }
    }

    enum account_result result =
        account_update_root(
            name,
            current,
            new_name,
            next
        );

    if (result == ACCOUNT_OK) {
        copy_string(name, new_name);

        status_ok(
            console,
            rename
                ? "Root username updated."
                : "Root password updated."
        );

    } else if (result == ACCOUNT_AUTH_FAILED) {
        print_line(
            console,
            "Current password incorrect or account unavailable."
        );

    } else if (result == ACCOUNT_NO_ENTROPY) {
        print_line(
            console,
            "Hardware randomness unavailable. No changes made."
        );

    } else if (result == ACCOUNT_STORAGE_ERROR) {
        print_line(
            console,
            "Account write could not be verified. Logging out."
        );

        active = false;

    } else {
        print_line(console, "Invalid account settings.");
    }

done:

    crypto_wipe(current, sizeof(current));
    crypto_wipe(next, sizeof(next));
    crypto_wipe(confirm, sizeof(confirm));
    crypto_wipe(new_name, sizeof(new_name));

    return active;
}

_Noreturn void shell_run(struct vga_console *console)
{
    char name[ACCOUNT_NAME_MAX + 1];
    char cwd[SHELL_PATH_CAPACITY];
    char line[SHELL_LINE_CAPACITY];

    struct system_config cfg;

    /*
     * Verify the kernel heap before starting
     * account configuration or authentication.
     */

    if (heap_self_test()) {
        status_ok(console, "Kernel heap initialized.");

    } else {
        print_line(console, "Kernel heap self-test failed.");

        for (;;)
            __asm__ volatile ("cli; hlt");
    }

    for (;;) {
        unlocked_session(console, name);

        if (!config_init(&cfg)) {
            copy_string(cfg.hostname, "nullos");

            cfg.clock_24h = true;

            print_line(
                console,
                "Configuration unavailable; using defaults."
            );
        }

        copy_string(cwd, "/root");

        for (;;) {
            vga_set_color(
                console,
                VGA_LIGHT_CYAN,
                VGA_BLACK
            );

            vga_write(console, name);
            vga_putc(console, '@');

            vga_write(console, cfg.hostname);
            vga_putc(console, ':');

            vga_write(console, cwd);
            vga_write(console, "# ");

            vga_set_color(
                console,
                VGA_LIGHT_GREY,
                VGA_BLACK
            );

            if (!read_line(
                console,
                line,
                sizeof(line),
                false
            )) {
                print_line(console, "Command too long.");
                continue;
            }

            bool active;

            if (command_is(line, "passwd")) {
                active = update_account(
                    console,
                    name,
                    false
                );

            } else if (
                command_is(line, "account rename")
            ) {
                active = update_account(
                    console,
                    name,
                    true
                );

            } else if (memory_command(console, line)) {
                active = true;

            } else {
                bool help = command_is(line, "help");

                active = commands_execute(
                    console,
                    cwd,
                    line,
                    name,
                    &cfg,
                    read_line
                );

                if (help) {
                    print_line(
                        console,
                        "passwd | account rename"
                    );

                    print_line(
                        console,
                        "free meminfo heapstat heaptest"
                    );
                }
            }

            crypto_wipe(line, sizeof(line));

            if (!active)
                break;
        }

        vga_clear(console);

        print_line(
            console,
            "Current identity: nullos"
        );
    }
}
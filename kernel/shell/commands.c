#include "commands.h"
#include "help.h"
#include "user_bridge.h"
#include "../drivers/legacy.h"
#include "../fs/nullfs.h"
#include "../fs/remove.h"
#include "../fs/recovery.h"

#define TEXT_MAX 4096u

/* ==================================================
 * STRING UTILITIES
 * ================================================== */

static bool equal(const char *a, const char *b)
{
    while (*a && *a == *b) {
        ++a;
        ++b;
    }

    return *a == *b;
}

static bool space(char c)
{
    return c == ' ' || c == '\t';
}

static unsigned length(const char *s)
{
    unsigned n = 0;

    while (s[n])
        ++n;

    return n;
}

static void copy_string(char *out, const char *in)
{
    while ((*out++ = *in++)) {}
}

static char *split(char *s)
{
    while (*s && !space(*s))
        ++s;

    if (*s)
        *s++ = 0;

    while (space(*s))
        ++s;

    return s;
}

/* ==================================================
 * CONSOLE OUTPUT
 * ================================================== */

static void print_line(
    struct vga_console *c,
    const char *s
)
{
    vga_write(c, s);
    vga_putc(c, '\n');
}

static void number(
    struct vga_console *c,
    uint64_t n
)
{
    char digits[20];
    unsigned i = 0;

    do {
        digits[i++] = '0' + n % 10;
        n /= 10;
    } while (n);

    while (i)
        vga_putc(c, digits[--i]);
}

static void metric(
    struct vga_console *c,
    const char *label,
    uint64_t n
)
{
    vga_write(c, label);
    number(c, n);
    vga_putc(c, '\n');
}

static void status_ok(
    struct vga_console *c,
    const char *s
)
{
    vga_write(c, "[  ");

    vga_set_color(
        c,
        VGA_LIGHT_GREEN,
        VGA_BLACK
    );

    vga_write(c, "OK");

    vga_set_color(
        c,
        VGA_LIGHT_GREY,
        VGA_BLACK
    );

    vga_write(c, "  ] ");

    print_line(c, s);
}

/* ==================================================
 * PATH MANAGEMENT
 * ================================================== */

static bool resolve_path(
    const char *cwd,
    const char *input,
    char *path
)
{
    unsigned length = 1;

    path[0] = '/';

    if (*input != '/') {
        while (cwd[length]) {
            path[length] = cwd[length];
            ++length;
        }
    }

    path[length] = 0;

    while (*input) {

        if (*input == '/') {
            ++input;
            continue;
        }

        const char *start = input;
        unsigned count = 0;

        while (*input && *input != '/') {
            unsigned char c = *input++;

            if (++count > NULLFS_NAME_MAX ||
                c < 32 || c > 126)
                return false;
        }

        if (count == 1 && start[0] == '.')
            continue;

        if (count == 2 &&
            start[0] == '.' &&
            start[1] == '.') {

            while (length > 1 &&
                   path[length - 1] != '/')
                --length;

            if (length > 1)
                --length;

            path[length] = 0;

            continue;
        }

        unsigned depth = 0;

        for (unsigned i = 0; i < length; ++i) {
            if (path[i] == '/' && i + 1 < length)
                ++depth;
        }

        if (depth >= NULLFS_PATH_DEPTH ||
            length + (length > 1) + count >=
                SHELL_PATH_CAPACITY)
            return false;

        if (length > 1)
            path[length++] = '/';

        for (unsigned i = 0; i < count; ++i)
            path[length++] = start[i];

        path[length] = 0;
    }

    return true;
}

static bool private_file(const char *path)
{
    return equal(path, "/root/.account") ||
           equal(path, CONFIG_PATH);
}

static bool protected_file(const char *path)
{
    return private_file(path) ||
           equal(path, "/etc/os-release");
}

static bool reserved_dir(const char *path)
{
    const char *const dirs[] = {
        "/",
        "/bin",
        "/dev",
        "/etc",
        "/home",
        "/root",
        "/system",
        "/tmp",
        "/usr",
        "/usr/bin",
        "/var",
        "/var/lib",
        "/var/lib/packages",
        "/var/log",
        "/apps"
    };

    for (unsigned i = 0;
         i < sizeof(dirs) / sizeof(dirs[0]);
         ++i) {

        if (equal(path, dirs[i]))
            return true;
    }

    return false;
}

static bool ancestor(
    const char *path,
    const char *cwd
)
{
    while (*path && *path == *cwd) {
        ++path;
        ++cwd;
    }

    return !*path &&
           (!*cwd || *cwd == '/');
}

/* ==================================================
 * TEXT FILE OPERATIONS
 * ================================================== */

static void output_text(
    struct vga_console *c,
    const char *data,
    unsigned n
)
{
    for (unsigned i = 0; i < n; ++i) {
        unsigned char ch = data[i];

        vga_putc(
            c,
            ch == '\n' ||
            (ch >= 32 && ch <= 126) ?
                ch : '?'
        );
    }

    if (!n || data[n - 1] != '\n')
        vga_putc(c, '\n');
}

static bool load_text(
    struct vga_console *c,
    const char *p,
    char *data,
    uint32_t *n
)
{
    if (private_file(p) ||
        !nullfs_read_file(
            p,
            data,
            TEXT_MAX,
            n
        )) {

        print_line(
            c,
            "File unavailable or exceeds 4096 bytes."
        );

        return false;
    }

    return true;
}

static bool save_text(
    const char *p,
    const char *data,
    uint32_t n,
    bool overwrite
)
{
    struct nullfs_entry e;

    if (protected_file(p))
        return false;

    if (nullfs_lookup(p, &e)) {

        if (!overwrite ||
            e.type != NULLFS_FILE)
            return false;

    } else if (!nullfs_create_entry(
        p,
        NULLFS_FILE,
        0
    )) {
        return false;
    }

    return nullfs_write_file(p, data, n);
}

/* ==================================================
 * NULLEDIT TEXT EDITOR
 * ================================================== */

static void edit(
    struct vga_console *c,
    const char *path,
    shell_input_fn input
)
{
    char data[TEXT_MAX];
    char line[SHELL_LINE_CAPACITY];

    uint32_t n = 0;

    struct nullfs_entry e;

    if (protected_file(path)) {
        print_line(c, "Protected file.");
        return;
    }

    if (nullfs_lookup(path, &e) &&
        !load_text(c, path, data, &n))
        return;

    /* Refuse binary file editing. */

    for (uint32_t i = 0; i < n; ++i) {
        if (data[i] != '\n' &&
            ((unsigned char)data[i] < 32 ||
             (unsigned char)data[i] > 126)) {

            print_line(
                c,
                "Not a printable text file."
            );

            return;
        }
    }

    print_line(
        c,
        "NullEdit: append lines; .show .clear .save .quit"
    );

    if (n)
        output_text(c, data, n);

    for (;;) {

        vga_write(c, "edit> ");

        if (!input(
            c,
            line,
            sizeof(line),
            false
        )) {
            print_line(c, "Line too long.");
            continue;
        }

        if (equal(line, ".quit"))
            return;

        if (equal(line, ".show")) {
            output_text(c, data, n);
            continue;
        }

        if (equal(line, ".clear")) {
            n = 0;
            continue;
        }

        if (equal(line, ".save")) {

            if (save_text(path, data, n, true)) {
                status_ok(c, "File saved.");
                return;
            }

            print_line(
                c,
                "Save failed; buffer retained."
            );

            continue;
        }

        unsigned len = length(line);

        unsigned separator =
            n && data[n - 1] != '\n';

        if (len + 1 + separator > TEXT_MAX - n) {

            print_line(
                c,
                "Editor capacity reached."
            );

            continue;
        }

        if (separator)
            data[n++] = '\n';

        for (unsigned i = 0; i < len; ++i)
            data[n++] = line[i];

        data[n++] = '\n';
    }
}

/* ==================================================
 * FILESYSTEM COMMANDS
 * ================================================== */

struct list_context {
    struct vga_console *console;
    const char *path;
    unsigned count;
};

static void list_entry(
    const struct nullfs_entry *entry,
    void *context
)
{
    struct list_context *list = context;

    if (equal(list->path, "/root") &&
        equal(entry->name, ".account")) {
        return;
    }

    struct vga_console *console =
        list->console;

    vga_set_color(
        console,
        entry->type == NULLFS_DIRECTORY
            ? VGA_LIGHT_CYAN
            : VGA_LIGHT_GREY,
        VGA_BLACK
    );

    vga_write(console, entry->name);

    if (entry->type == NULLFS_DIRECTORY)
        vga_putc(console, '/');

    vga_putc(console, '\n');

    ++list->count;
}

struct cat_context {
    struct vga_console *console;
    char last;
};

static void cat_chunk(
    const void *data,
    uint32_t count,
    void *context
)
{
    struct cat_context *cat = context;
    const unsigned char *bytes = data;

    for (uint32_t i = 0; i < count; ++i) {
        unsigned char ch = bytes[i];

        if (ch == '\r')
            continue;

        cat->last =
            (ch == '\n' ||
             ch == '\t' ||
             (ch >= 32 && ch <= 126))
                ? (char)ch
                : '?';

        vga_putc(cat->console, cat->last);
    }
}

static bool file_commands(
    struct vga_console *c,
    char *cwd,
    char *cmd,
    char *arg,
    shell_input_fn input
)
{
    char p[SHELL_PATH_CAPACITY];
    char q[SHELL_PATH_CAPACITY];

    struct nullfs_entry e;

    if (equal(cmd, "cat")) {
        if (!*arg) {
            print_line(c, "Usage: cat PATH");
            return true;
        }

        if (!resolve_path(cwd, arg, p) ||
            private_file(p)) {
            print_line(
                c,
                "cat: Invalid or protected path."
            );
            return true;
        }

        if (!nullfs_lookup(p, &e)) {
            print_line(c, "cat: File not found.");
            return true;
        }

        if (e.type != NULLFS_FILE) {
            print_line(c, "cat: Path is a directory.");
            return true;
        }

        struct cat_context context = {
            c,
            '\n'
        };

        bool ok = nullfs_stream_file(
            p,
            cat_chunk,
            &context
        );

        if (context.last != '\n')
            vga_putc(c, '\n');

        if (!ok) {
            print_line(
                c,
                "cat: File read failed."
            );
        }

        return true;
    }

    /* echo */

    if (equal(cmd, "echo")) {

        print_line(c, arg);

    /* df */

    } else if (equal(cmd, "df") && !*arg) {

        struct nullfs_volume v;
        uint32_t free;

        if (!nullfs_get_volume(&v) ||
            !nullfs_free_count(&free) ||
            v.first_data_block > v.blocks ||
            free > v.blocks - v.first_data_block) {

            print_line(c, "Volume unavailable.");

        } else {

            metric(
                c,
                "Data pool bytes: ",
                (uint64_t)(
                    v.blocks - v.first_data_block
                ) * NULLFS_BLOCK_SIZE
            );

            metric(
                c,
                "Allocated bytes: ",
                (uint64_t)(
                    v.blocks -
                    v.first_data_block -
                    free
                ) * NULLFS_BLOCK_SIZE
            );

            metric(
                c,
                "Free bytes: ",
                (uint64_t)free * NULLFS_BLOCK_SIZE
            );
        }

    /* Read-only filesystem check */

    } else if (equal(cmd, "fsck") && !*arg) {

        struct nullfs_fsck_report r;

        if (!nullfs_fsck(false, &r)) {

            print_line(
                c,
                "Filesystem check failed."
            );

        } else {

            metric(
                c,
                "Referenced blocks: ",
                r.referenced_blocks
            );

            metric(
                c,
                "Free blocks: ",
                r.free_blocks
            );

            metric(
                c,
                "Orphan blocks: ",
                r.orphan_blocks
            );
        }

    /* write and cp */

    } else if (
        equal(cmd, "write") ||
        equal(cmd, "cp")
    ) {

        char *rest = split(arg);

        if (!*arg ||
            *arg == '-' ||
            !resolve_path(cwd, arg, p) ||
            private_file(p)) {

            print_line(
                c,
                "Invalid or protected path."
            );

            return true;
        }

        if (equal(cmd, "write")) {

            if (save_text(
                p,
                rest,
                length(rest),
                true
            )) {
                status_ok(c, "File written.");
            } else {
                print_line(c, "Write failed.");
            }

        } else {

            char data[TEXT_MAX];
            uint32_t n;

            if (!*rest ||
                !resolve_path(cwd, rest, q) ||
                protected_file(q) ||
                equal(p, q)) {

                print_line(
                    c,
                    "Usage: cp SOURCE DESTINATION"
                );

            } else if (load_text(c, p, data, &n)) {

                if (save_text(q, data, n, false)) {

                    status_ok(c, "File copied.");

                } else {

                    print_line(
                        c,
                        "Copy failed; destination must not exist."
                    );
                }
            }
        }

    /* Individual file operations */

    } else if (
        equal(cmd, "rm") ||
        equal(cmd, "rmdir") ||
        equal(cmd, "stat") ||
        equal(cmd, "edit") ||
        equal(cmd, "head") ||
        equal(cmd, "tail") ||
        equal(cmd, "wc")
    ) {

        if (!*arg ||
            *arg == '-' ||
            !resolve_path(cwd, arg, p) ||
            private_file(p)) {

            print_line(
                c,
                "Invalid or protected path."
            );

            return true;
        }

        /* Text editor */

        if (equal(cmd, "edit")) {

            edit(c, p, input);

        /* File and directory removal */

        } else if (
            equal(cmd, "rm") ||
            equal(cmd, "rmdir")
        ) {

            bool dir = equal(cmd, "rmdir");

            if (protected_file(p) ||
                reserved_dir(p) ||
                (dir && ancestor(p, cwd))) {

                print_line(
                    c,
                    "Protected or active directory."
                );

                return true;
            }

            vga_write(c, "Remove ");
            vga_write(c, p);
            vga_write(c, "? [y/N]: ");

            char answer[8];

            if (!input(
                c,
                answer,
                sizeof(answer),
                false
            ) || !equal(answer, "y")) {

                print_line(c, "Cancelled.");

            } else if (
                dir ?
                nullfs_rmdir(p) :
                nullfs_unlink(p)
            ) {

                status_ok(c, "Entry removed.");

            } else {

                print_line(c, "Removal failed.");
            }

        /* File metadata */

        } else if (equal(cmd, "stat")) {

            if (!nullfs_lookup(p, &e)) {

                print_line(c, "Entry unavailable.");

            } else {

                print_line(c, p);

                print_line(
                    c,
                    e.type == NULLFS_DIRECTORY ?
                        "Directory" : "File"
                );

                metric(c, "Size (bytes): ", e.size);

                metric(
                    c,
                    "First block: ",
                    e.first_block
                );

                metric(
                    c,
                    "Created seconds since midnight: ",
                    e.created_seconds
                );
            }

        } else {

            char data[TEXT_MAX];
            uint32_t n;

            if (!load_text(c, p, data, &n))
                return true;

            /* Word count */

            if (equal(cmd, "wc")) {

                unsigned lines = 0;
                unsigned words = 0;
                bool in_word = false;

                for (unsigned i = 0; i < n; ++i) {

                    char ch = data[i];

                    bool white =
                        space(ch) ||
                        ch == '\n' ||
                        ch == '\r' ||
                        ch == '\v' ||
                        ch == '\f';

                    if (ch == '\n')
                        ++lines;

                    if (!white && !in_word)
                        ++words;

                    in_word = !white;
                }

                metric(c, "Newlines: ", lines);
                metric(c, "Words: ", words);
                metric(c, "Bytes: ", n);

            /* First 10 lines */

            } else if (equal(cmd, "head")) {

                unsigned end = 0;
                unsigned lines = 0;

                while (end < n && lines < 10) {
                    if (data[end++] == '\n')
                        ++lines;
                }

                output_text(c, data, end);

            /* Last 10 lines */

            } else if (equal(cmd, "tail")) {

                unsigned start = n;
                unsigned lines = 0;

                while (start) {

                    --start;

                    if (data[start] == '\n' &&
                        start + 1 < n &&
                        ++lines == 10) {

                        ++start;
                        break;
                    }
                }

                output_text(
                    c,
                    data + start,
                    n - start
                );

            /* cat */

            } else {

                output_text(c, data, n);
            }
        }

    } else {

        return false;
    }

    return true;
}

/* ==================================================
 * DRIVER AND PACKAGE UTILITIES
 * ================================================== */

static bool tools(
    struct vga_console *c,
    const char *cmd,
    char *arg
)
{
    /* Dynamic module status */

    if (equal(cmd, "lsmod") && !*arg) {

        print_line(
            c,
            "No loadable modules; built-in drivers are listed by drivers."
        );

    /* Built-in drivers */

    } else if (equal(cmd, "drivers")) {

        if (!*arg || equal(arg, "list")) {

            print_line(c, "Built-in kernel components:");

            print_line(c, "vga       Text console");
            print_line(c, "keyboard  PS/2 keyboard");
            print_line(c, "pic       Legacy interrupt controller");
            print_line(c, "pit       Interval timer");
            print_line(c, "rtc       CMOS real-time clock");
            print_line(c, "ata       IDE disk driver");

            print_line(
                c,
                "Dynamic modules: not supported."
            );

        } else if (equal(arg, "status")) {

            struct rtc_time t;
            struct nullfs_volume v;

            print_line(
                c,
                rtc_read(&t) ?
                    "RTC: readable" :
                    "RTC: read failed"
            );

            print_line(
                c,
                nullfs_get_volume(&v) ?
                    "NullFS: mounted" :
                    "NullFS: unavailable"
            );

        } else {

            print_line(
                c,
                "Usage: drivers [list|status]"
            );
        }

    /* Package database */

    } else if (equal(cmd, "pkg")) {

        if (!*arg || equal(arg, "help")) {

            print_line(
                c,
                "pkg list | pkg status | pkg info NAME"
            );

        } else if (
            equal(arg, "status") ||
            equal(arg, "list")
        ) {

            struct nullfs_entry e;
            unsigned count = 0;

            if (!nullfs_lookup(
                "/var/lib/packages",
                &e
            ) || e.type != NULLFS_DIRECTORY) {

                print_line(
                    c,
                    "Package database unavailable."
                );

                return true;
            }

            for (unsigned i = 0;
                 i < NULLFS_ROOT_ENTRIES;
                 ++i) {

                if (nullfs_entry_at_path(
                    "/var/lib/packages",
                    i,
                    &e
                ) && e.type == NULLFS_FILE) {

                    ++count;

                    if (equal(arg, "list"))
                        print_line(c, e.name);
                }
            }

            metric(
                c,
                "Package records: ",
                count
            );

            print_line(
                c,
                "Package installation and execution not implemented."
            );

        } else {

            char *name = split(arg);

            if (equal(arg, "info") &&
                *name &&
                length(name) <= NULLFS_NAME_MAX &&
                !equal(name, ".") &&
                !equal(name, "..")) {

                for (unsigned i = 0; name[i]; ++i) {

                    if (name[i] == '/') {

                        print_line(
                            c,
                            "Invalid package name."
                        );

                        return true;
                    }
                }

                char p[SHELL_PATH_CAPACITY] =
                    "/var/lib/packages/";

                copy_string(
                    p + length(p),
                    name
                );

                char data[TEXT_MAX];
                uint32_t n;

                if (load_text(c, p, data, &n))
                    output_text(c, data, n);

            } else {

                print_line(
                    c,
                    "Package command unavailable. Use pkg help."
                );
            }
        }

    } else {

        return false;
    }

    return true;
}

/* ==================================================
 * REAL-TIME CLOCK
 * ================================================== */

static void two_digits(
    struct vga_console *c,
    unsigned n
)
{
    vga_putc(c, '0' + (n / 10) % 10);
    vga_putc(c, '0' + n % 10);
}

static void show_time(
    struct vga_console *c,
    const struct system_config *cfg
)
{
    struct rtc_time t;

    if (!rtc_read(&t) ||
        t.hour > 23 ||
        t.minute > 59 ||
        t.second > 59) {

        print_line(c, "RTC unavailable.");

        return;
    }

    unsigned hour = t.hour;

    if (!cfg->clock_24h)
        hour = hour % 12 ? hour % 12 : 12;

    two_digits(c, hour);
    vga_putc(c, ':');

    two_digits(c, t.minute);
    vga_putc(c, ':');

    two_digits(c, t.second);

    if (!cfg->clock_24h)
        vga_write(
            c,
            t.hour >= 12 ? " PM" : " AM"
        );

    vga_putc(c, '\n');
}

/* ==================================================
 * COMMAND DISPATCHER
 * ================================================== */

bool commands_execute(
    struct vga_console *console,
    char cwd[SHELL_PATH_CAPACITY],
    char *line,
    const char *name,
    struct system_config *cfg,
    shell_input_fn input
)
{
    while (space(*line))
        ++line;

    if (!*line)
        return true;

    char *argument = split(line);

    char path[SHELL_PATH_CAPACITY];

    struct nullfs_entry entry;

    if (equal(line, "logout") && !*argument)
        return false;

    if (equal(line, "spawn") && *argument) {
        if (!resolve_path(cwd, argument, path) ||
            private_file(path)) {

            print_line(console, "Invalid executable path.");
            return true;
        }

        argument = path;
    }

    if (user_shell_command(console, line, argument))
        return true;

    /* Dispatch specialized command groups. */

    if (file_commands(
        console,
        cwd,
        line,
        argument,
        input
    ) || tools(
        console,
        line,
        argument
    ))
        return true;

    /* Kernel information */

    if (equal(line, "uname") &&
        (!*argument || equal(argument, "-a"))) {

        print_line(
            console,
            "NullOS 0.0.1 x86_64"
        );

    /* Help */

    } else if (equal(line, "help")) {
        shell_help(console, argument);

    /* Hostname */

    } else if (equal(line, "hostname")) {

        if (!*argument) {

            print_line(
                console,
                cfg->hostname
            );

        } else if (!config_valid_hostname(argument)) {

            print_line(
                console,
                "Invalid hostname."
            );

        } else {

            struct system_config next = *cfg;

            copy_string(next.hostname, argument);

            if (config_save(&next)) {

                *cfg = next;

                status_ok(
                    console,
                    "Hostname saved."
                );

            } else {

                print_line(
                    console,
                    "Unable to save hostname."
                );
            }
        }

    /* Clock format */

    } else if (equal(line, "clock")) {

        if (!*argument) {

            print_line(
                console,
                cfg->clock_24h ?
                    "24-hour" :
                    "12-hour"
            );

        } else if (
            equal(argument, "12") ||
            equal(argument, "24")
        ) {

            struct system_config next = *cfg;

            next.clock_24h = equal(argument, "24");

            if (config_save(&next)) {

                *cfg = next;

                status_ok(
                    console,
                    "Clock format saved."
                );

            } else {

                print_line(
                    console,
                    "Unable to save clock format."
                );
            }

        } else {

            print_line(
                console,
                "Usage: clock [12|24]"
            );
        }

    } else if (equal(line, "time") && !*argument) {

        show_time(console, cfg);

    /* Settings */

    } else if (equal(line, "settings") && !*argument) {

        vga_write(console, "Hostname: ");
        print_line(console, cfg->hostname);

        vga_write(console, "Clock format: ");

        print_line(
            console,
            cfg->clock_24h ?
                "24-hour" :
                "12-hour"
        );

        vga_write(console, "Configuration: ");

        print_line(console, CONFIG_PATH);

    /* Account commands */

    } else if (equal(line, "account") && !*argument) {

        vga_write(console, "Administrator: ");
        print_line(console, name);

        print_line(console, "UID: 0");
        print_line(console, "Home: /root");

    } else if (equal(line, "whoami") && !*argument) {

        print_line(console, name);

    } else if (equal(line, "id") && !*argument) {

        vga_write(console, "uid=0(");
        vga_write(console, name);

        print_line(console, ") gid=0(root)");

    /* Terminal */

    } else if (equal(line, "pwd") && !*argument) {

        print_line(console, cwd);

    } else if (equal(line, "clear") && !*argument) {

        vga_clear(console);

    /* File and directory creation */

    } else if (
        equal(line, "mkdir") ||
        equal(line, "touch")
    ) {

        if (!*argument ||
            !resolve_path(cwd, argument, path) ||
            protected_file(path) ||
            !nullfs_create_entry(
                path,
                equal(line, "mkdir") ?
                    NULLFS_DIRECTORY :
                    NULLFS_FILE,
                0
            )) {

            print_line(
                console,
                "Unable to create entry."
            );
        }

    /* Directory navigation */

    } else if (
        equal(line, "ls") ||
        equal(line, "cd")
    ) {
        bool cd = equal(line, "cd");

        const char *target =
            *argument
                ? argument
                : (cd ? "/root" : ".");

        if (!resolve_path(cwd, target, path) ||
            !nullfs_lookup(path, &entry)) {
            print_line(
                console,
                cd
                    ? "cd: Directory unavailable."
                    : "ls: Path unavailable."
            );

            return true;
        }

        if (cd) {
            if (entry.type != NULLFS_DIRECTORY) {
                print_line(
                    console,
                    "cd: Not a directory."
                );
                return true;
            }

            copy_string(cwd, path);
            return true;
        }

        struct list_context context = {
            console,
            path,
            0
        };

        if (entry.type == NULLFS_DIRECTORY) {
            if (!nullfs_list_dir(
                path,
                list_entry,
                &context
            )) {
                print_line(
                    console,
                    "ls: Directory read failed."
                );

            } else if (!context.count) {
                print_line(
                    console,
                    "(No visible entries)"
                );
            }

        } else if (!private_file(path)) {
            list_entry(&entry, &context);

        } else {
            print_line(console, "ls: Protected path.");
        }

        vga_set_color(
            console,
            VGA_LIGHT_GREY,
            VGA_BLACK
        );

    } else {

        print_line(
            console,
            "Unknown command. Use help."
        );
    }

    return true;
}
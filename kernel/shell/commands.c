#include "commands.h"
#include "../security/identity.h"
#include "../security/crypto.h"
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
    return equal(path,AUTH_PATH) || equal(path,IDENTITY_PATH) || equal(path,NF_META) || equal(path, "/root/.account") ||
           equal(path, CONFIG_PATH);
}

static bool protected_file(const char *path)
{
    return private_file(path) || equal(path,"/packages") ||
           (length(path)>=10 && crypto_equal((const uint8_t*)path,(const uint8_t*)"/packages/",10)) ||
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
        "/boot",
        "/lib",
        "/mnt",
        "/opt",
        "/proc",
        "/run",
        "/sbin",
        "/sys",
        "/usr/lib",
        "/usr/share",
        "/var/cache",
        "/var/tmp",
        "/packages",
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
                "Use pkg sync, then pkg run NAME.npkg [--entry MEMBER] [ARGS]."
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


static void nf_print(struct vga_console *c,const char *path,
                     const struct nullfs_entry *e,bool detail)
{
    uint8_t saved=c->color;
    if (detail) {
        unsigned mode,uid;
        if (!nf_attr(path,&mode,&uid,false)) {
            print_line(c,"ls: metadata read error");return;
        }
        vga_putc(c,e->type==NULLFS_DIRECTORY?'d':'-');
        for (unsigned k=0;k<9;k++)
            vga_putc(c,(mode&(0400u>>k))?"rwx"[k%3]:'-');
        vga_write(c,"  uid="); number(c,uid);
        vga_write(c,"  "); number(c,e->size); vga_write(c," B  ");
    }
    if (e->type==NULLFS_DIRECTORY) vga_set_color(c,VGA_LIGHT_CYAN,VGA_BLACK);
    vga_write(c,e->name);
    if (e->type==NULLFS_DIRECTORY) vga_putc(c,'/');
    c->color=saved;
    vga_putc(c,'\n');
}

static bool nf_walk(struct vga_console *c,char *p,const char *cmd,
                    const char *match,bool all,bool detail)
{
    struct nullfs_entry e;
    if (!nullfs_lookup(p,&e) || equal(p,IDENTITY_PATH) || equal(p,NF_META) || equal(p,"/root/.account")) return false;
    bool ls=equal(cmd,"ls"),tree=equal(cmd,"tree"),find=equal(cmd,"find");
    bool dir=e.type==NULLFS_DIRECTORY;
    if (ls && !dir) { nf_print(c,p,&e,detail);return true; }
    if (tree || (find && (!*match || equal(match,e.name)))) print_line(c,p);
    uint64_t bytes=dir?0:e.size;
    unsigned count=0,d=0;
    struct frame {uint32_t block;unsigned slot,len;};
    struct frame stack[NULLFS_PATH_DEPTH+1];
    stack[0]=(struct frame){e.first_block,0,length(p)};
    while (dir) {
        struct frame *f=&stack[d];
        p[f->len]=0;
        if (f->slot==NULLFS_ROOT_ENTRIES) {
            if (!d) break;
            --d;continue;
        }
        int r=nf_slot(f->block,f->slot++,&e);
        if (r<0) return false;
        if (!r || (e.name[0]=='.' && !all)) continue;
        unsigned n=f->len;
        if (n>1 && n+1<SHELL_PATH_CAPACITY) p[n++]='/';
        if (n+length(e.name)>=SHELL_PATH_CAPACITY) return false;
        copy_string(p+n,e.name);
        if (equal(p,IDENTITY_PATH) || equal(p,NF_META) || equal(p,"/root/.account")) continue;
        ++count;
        if (ls) {nf_print(c,p,&e,detail); continue;}
        if (tree) {
            for (unsigned k=0;k<d;k++) vga_write(c,"  ");
            vga_write(c,"|- ");nf_print(c,p,&e,false);
        }
        if (find && (!*match || equal(match,e.name))) print_line(c,p);
        if (e.type==NULLFS_FILE) bytes+=e.size;
        else {
            if (d>=NULLFS_PATH_DEPTH) return false;
            stack[++d]=(struct frame){e.first_block,0,length(p)};
        }
    }
    if (ls && !count) print_line(c,"(No visible entries)");
    if (equal(cmd,"du")) metric(c,"File bytes: ",bytes);
    return true;
}

static void nf_file(struct vga_console *c,const char *p)
{
    struct nullfs_entry e;
    uint8_t block[NULLFS_BLOCK_SIZE];
    if (private_file(p) || !nullfs_lookup(p,&e)) {
        print_line(c,"file: protected or unavailable");return;
    }
    if (e.type==NULLFS_DIRECTORY) {print_line(c,"directory");return;}
    if (!e.size) {print_line(c,"empty file");return;}
    if (!nullfs_read_block(e.first_block,block)) {
        print_line(c,"file: read error");return;
    }
    uint8_t *b=block+4;
    if (e.size>=4 && b[0]==127 && b[1]=='E' && b[2]=='L' && b[3]=='F') {
        print_line(c,"ELF binary");return;
    }
    for (unsigned i=0;i<e.size && i<sizeof block-4;i++)
        if ((b[i]<32 || b[i]>126) && b[i]!=9 && b[i]!=10 && b[i]!=13) {
            print_line(c,"binary or non-ASCII data");return;
        }
    print_line(c,e.size>sizeof block-4?"ASCII text (sample)":"ASCII text");
}

static bool nf_commands(struct vga_console *c,const char *cwd,
                        const char *cmd,char *arg)
{
    bool ls=equal(cmd,"ls"),find=equal(cmd,"find"),mv=equal(cmd,"mv");
    bool mode=equal(cmd,"chmod"),owner=equal(cmd,"chown");
    bool real=equal(cmd,"realpath"),file=equal(cmd,"file");
    if (!ls && !find && !mv && !mode && !owner && !real && !file &&
        !equal(cmd,"tree") && !equal(cmd,"du")) return false;
    char p[SHELL_PATH_CAPACITY],q[SHELL_PATH_CAPACITY];
    bool all=!ls,detail=false;
    while (ls && *arg=='-') {
        char *next=split(arg);
        if (equal(arg,"--")) {arg=next;break;}
        if (!arg[1]) goto usage;
        for (unsigned i=1;arg[i];i++) {
            if (arg[i]=='a') all=true;
            else if (arg[i]=='l') detail=true;
            else goto usage;
        }
        arg=next;
    }
    char *param=arg,*match="";
    if (mode || owner) arg=split(arg);
    if (find) match=split(arg);
    if (mv) {
        char *to=split(arg);
        if (!*arg || !*to || !resolve_path(cwd,arg,p) ||
            !resolve_path(cwd,to,q)) goto usage;
        struct nullfs_entry dest,src;
        if (nullfs_lookup(q,&dest) && dest.type==NULLFS_DIRECTORY) {
            char base[SHELL_PATH_CAPACITY];
            copy_string(base,q);
            if (!nullfs_lookup(p,&src) || !resolve_path(base,src.name,q)) goto usage;
        }
        if (!protected_file(p) && nullfs_lookup(p,&src) &&
            src.type==NULLFS_FILE && src.size>65536) {
            const char *a=p,*b=q;
            while (*a && *a==*b) { ++a; ++b; }
            for (;*a;a++) if (*a=='/') {
                print_line(c,"mv: cross-directory file limit is 64 KiB");return true;
            }
            for (;*b;b++) if (*b=='/') {
                print_line(c,"mv: cross-directory file limit is 64 KiB");return true;
            }
        }
        if (protected_file(p) || protected_file(q) || reserved_dir(p) ||
            reserved_dir(q) || ancestor(p,cwd) || !nf_move(p,q))
            print_line(c,"mv: failed; check paths and destination (no overwrite)");
        return true;
    }
    if (!*arg && (mode || owner || real || file)) goto usage;
    if (!resolve_path(cwd,*arg?arg:".",p)) goto usage;
    if (mode || owner) {
        unsigned m,u,v=0,base=mode?8:10;
        if (!*param || (mode && length(param)!=3)) goto usage;
        for (;*param;param++) {
            unsigned digit=(unsigned)(*param-'0');
            if (digit>=base || v>(65535u-digit)/base) goto usage;
            v=v*base+digit;
        }
        if (protected_file(p) || !nf_attr(p,&m,&u,false)) goto usage;
        if (mode) m=v; else u=v;
        if (!nf_attr(p,&m,&u,true)) print_line(c,"Cannot save attributes.");
    } else if (file) nf_file(c,p);
    else if (real) {
        struct nullfs_entry e;
        if (nullfs_lookup(p,&e) && !private_file(p)) print_line(c,p);
        else print_line(c,"realpath: not found");
    } else if (!nf_walk(c,p,cmd,match,all,detail))
        print_line(c,"Path unavailable or directory read failed.");
    return true;
usage:
    print_line(c,"Invalid arguments or protected path. See help Files.");
    return true;
}

static void identity_message(struct vga_console *c,enum identity_result status)
{
    switch(status) {
    case ID_OK: print_line(c,"Saved."); break;
    case ID_INVALID: print_line(c,"Invalid operation or protected name."); break;
    case ID_EXISTS: print_line(c,"Name or membership already exists."); break;
    case ID_FULL: print_line(c,"No free identity or membership slots."); break;
    case ID_GROUP_MISSING: print_line(c,"Unknown or reserved group."); break;
    case ID_BUSY: print_line(c,"Group still has members."); break;
    case ID_UNKNOWN: print_line(c,"No matching record."); break;
    case ID_HOME: print_line(c,"Home conflict or storage error. Check /home; mode must be 700."); break;
    case ID_LOCKED: print_line(c,"Set a password first."); break;
    case ID_DAMAGED: print_line(c,"Invalid identity database; refusing update."); break;
    case ID_ENTROPY: print_line(c,"Hardware randomness unavailable."); break;
    default: print_line(c,"Storage error. Check getent and /home before retrying."); break;
    }
}
static void change_password(struct vga_console *c,const char *name,shell_input_fn input)
{
    char a[ACCOUNT_PASSWORD_MAX+1]={0},b[ACCOUNT_PASSWORD_MAX+1]={0};
    const struct identity_record *u=identity_find(false,name);
    if(!u || !u->id || !input) {
        print_line(c,"Use passwd NAME for a regular user; passwd alone for root.");
        return;
    }
    vga_write(c,"New password: ");
    bool first=input(c,a,sizeof a,true);
    vga_write(c,"Confirm password: ");
    bool second=input(c,b,sizeof b,true);
    if(!first || !second || !*a || !crypto_equal((const uint8_t *)a,(const uint8_t *)b,sizeof a))
        print_line(c,"Empty, too long, or different passwords. Not saved.");
    else identity_message(c,identity_password(name,a));
    crypto_wipe(a,sizeof a);crypto_wipe(b,sizeof b);
}
static void show_identities(struct vga_console *c,bool g,const char *filter)
{
    unsigned count=0;
    for(unsigned i=0;i<identity_count(g);i++) {
        const struct identity_record *r=identity_at(g,i);
        if(*filter && !equal(filter,r->name)) continue;
        vga_write(c,r->name);
        vga_write(c,r->locked?":!:":":x:");number(c,r->id);vga_putc(c,':');
        if(g) {
            bool comma=false;
            for(unsigned j=1;j<identity_count(false);j++) {
                const struct identity_record *u=identity_at(false,j);
                if(u->gid==r->id || !identity_member(u,r->id)) continue;
                if(comma) vga_putc(c,',');
                vga_write(c,u->name);comma=true;
            }
        } else {
            number(c,r->gid);vga_write(c,"::");
            if(!i) vga_write(c,"/root");
            else if(*r->home) {vga_write(c,"/home/");vga_write(c,r->home);}
            vga_putc(c,':');
        }
        vga_putc(c,'\n');++count;
    }
    if(!count) identity_message(c,ID_UNKNOWN);
}
static bool identity_command(struct vga_console *c,const struct shell_session *s,
                             const char *cmd,char *arg,shell_input_fn input)
{
    bool query=equal(cmd,"getent"),groups=equal(cmd,"groups") && *arg;
    bool ga=equal(cmd,"groupadd"),ua=equal(cmd,"useradd");
    bool gd=equal(cmd,"groupdel"),ud=equal(cmd,"userdel");
    bool gm=equal(cmd,"groupmod"),um=equal(cmd,"usermod"),pw=equal(cmd,"passwd");
    if(!query&&!groups&&!ga&&!ua&&!gd&&!ud&&!gm&&!um&&!pw) return false;
    if(!s->authenticated || s->uid!=0) {
        print_line(c,"Administrator session required.");return true;
    }
    char *b=split(arg),*d=split(b),*tail=split(d);
    if(!*arg || *tail) goto usage;
    enum identity_result status=identity_load();
    if(status!=ID_OK) {identity_message(c,status);return true;}
    if(query && !*d && (equal(arg,"passwd") || equal(arg,"group"))) {
        show_identities(c,equal(arg,"group"),b);
    } else if(groups && !*b) {
        const struct identity_record *u=identity_find(false,arg);
        if(!u) { identity_message(c,ID_UNKNOWN);return true; }
        for(unsigned i=0;i<identity_count(true);i++) {
            const struct identity_record *g=identity_at(true,i);
            if(identity_member(u,g->id)) {vga_write(c,g->name);vga_putc(c,' ');}
        }
        vga_putc(c,'\n');
    } else if((ga && !*b) || (ua && !*d)) {
        status=identity_add(ga,arg,b);
        if(status==ID_OK && ua) print_line(c,"User saved; home created; login locked.");
        else identity_message(c,status);
    } else if((gd || ud) && !*b) {
        status=identity_edit(gd,arg,"delete","");
        if(status==ID_OK && ud) print_line(c,"Account removed; home and files retained.");
        else identity_message(c,status);
    } else if((gm||um) && *b && *d && equal(arg,gm?"-n":"-l")) {
        identity_message(c,identity_edit(gm,d,"rename",b));
    } else if(um && *b && !*d && (equal(arg,"-L") || equal(arg,"-U") || equal(arg,"-m"))) {
        identity_message(c,identity_edit(false,b,arg,""));
    } else if(um && *b && *d && (equal(arg,"-g") || equal(arg,"-aG") || equal(arg,"-rG"))) {
        identity_message(c,identity_edit(false,d,arg,b));
    } else if(pw && !*b) {
        change_password(c,arg,input);
    } else if(pw && equal(arg,"-S") && *b && !*d) {
        const struct identity_record *u=identity_find(false,b);
        if(!u || !u->id) identity_message(c,ID_INVALID);
        else {
            vga_write(c,u->locked?"locked; ":"unlocked; ");
            print_line(c,u->has_password?"password set":"no password");
        }
    } else goto usage;
    return true;
usage:
    print_line(c,"Invalid arguments. See help Accounts.");
    return true;
}

#include "access.inc"
#include "ast.inc"
#include "editor8.inc"
#include "native89.inc"
#include "packages143.inc"
#include "formats143.inc"
#include "git144.inc"

bool commands_execute(
    struct vga_console *console,
    char cwd[SHELL_PATH_CAPACITY],
    char *line,
    const struct shell_session *session,
    struct system_config *cfg,
    shell_input_fn input
)
{
    if (!session || !session->authenticated || !session->name[0] ||
        !session->home || !session->group)
        return false;

    const char *name = session->name;

    while (space(*line))
        ++line;

    if (!*line)
        return true;

    char *argument = split(line);
    if (equal(line,"logout") && !*argument) return false;
    if (session->must_change) {print_line(console,"Change administrator password first.");return true;}
    if(equal(line,"format")){
        if(session->uid)print_line(console,"Administrator required.");
        else format143(console,cwd,argument);
        return true;
    }
    if(ext143(line) || (equal(line,"pkg") && (equal(argument,"sync") || equal(argument,"run") ||
       (length(argument)>3 && space(argument[3]) && argument[0]=='r' && argument[1]=='u' && argument[2]=='n')))){
        if(session->uid)print_line(console,"Administrator required.");
        else if(!equal(line,"pkg"))package143(console,cwd,line,argument);
        else if(equal(argument,"sync"))print_line(console,sync143(console)?"Verified /packages.":"Check ast verify pkgstore and disk space.");
        else{
            char *file=split(argument),*args=split(file);
            package143(console,cwd,file,args);
        }
        return true;
    }
    if(equal(line,"exec") || equal(line,"elfinfo") || equal(line,"lx") || equal(line,"lxinfo")){
        command89(console,cwd,session->uid,equal(line,"elfinfo") || equal(line,"lxinfo"),
                  equal(line,"lx") || equal(line,"lxinfo"),argument);
        return true;
    }
    if(equal(line,"python")){
        launch142(console,cwd,session->uid,line,argument);return true;
    }
    if(equal(line,"git")){
        if(session->uid) print_line(console,"Root required.");
        else{
            if(exists85("/apps/git/git")){
                char cmd[SHELL_LINE_CAPACITY+32]="/apps/git/git ";
                append85(cmd,argument);execute142(console,cwd,0,false,false,cmd,true);
            }else git_cmd9(console,cwd,argument);
        }
        return true;
    }
    if(equal(line,"nano") || equal(line,"gnano") || equal(line,"nulledit")){
        editor8(console,cwd,session,cfg,argument);
        return true;
    }
#ifndef NULLOS_77_TEST
    if(equal(line,"reboot") || equal(line,"shutdown")){
        if(session->uid || *argument){print_line(console,"Root only; no arguments.");return true;}
        if(!ata_sync12()){print_line(console,"Disk flush failed. Cancelled.");return true;}
        if(power12(equal(line,"reboot"))){
            uint64_t start=timer_ticks();
            while(timer_ticks()-start<150)__asm__ volatile("hlt" ::: "memory");
        }
        print_line(console,"Power request unavailable. Use VirtualBox controls.");
        return true;
    }
#endif
    if(ip_cmd(console,line,argument)) return true;
#ifndef NULLOS_77_TEST
    if(equal(line,"ast") && equal(argument,"net seed")){
        if(session->uid || !input){print_line(console,"Administrator required.");return true;}
        char secret[65]={0};
        print_line(console,"Generate a fresh 64-digit hex value on your host for each boot.");
        print_line(console,"Never reuse it after a VM restore. Keep it private.");
        vga_write(console,"Host randomness (hidden): ");
        bool ok=input(console,secret,sizeof secret,true) && https_seed22(secret);
        crypto_wipe(secret,sizeof secret);
        print_line(console,ok?"TLS generator seeded. Try ast net check.":"Invalid seed. Enter 64 random hex digits.");
        return true;
    }
#endif
    if (equal(line,"ast")) {
        ast_run(console,session,cfg,argument,cwd);
#ifndef NULLOS_77_TEST
        release141();f141.len=0;
#endif
        return true;
    }
    if (!*argument && (equal(line,"cat") || equal(line,"stat") ||
        equal(line,"mkdir") || equal(line,"touch"))) {
        vga_write(console,"Usage: ");
        if (session->uid && equal(line,"stat")) vga_write(console,"sudo ");
        vga_write(console,line);
        print_line(console,equal(line,"mkdir")?" DIRECTORY":" PATH");
        return true;
    }
    if (access_command(console,cwd,session,line,argument,cfg,input)) return true;
    if (identity_command(console,session,line,argument,input)) return true;
    if (nf_commands(console,cwd,line,argument)) return true;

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

        metric(console, "UID: ", session->uid);
        metric(console, "GID: ", session->gid);
        vga_write(console, "Home: ");
        print_line(console, session->home);

    } else if (equal(line, "whoami") && !*argument) {

        print_line(console, name);

    } else if (equal(line, "groups") && !*argument) {
        print_line(console, session->group);

    } else if (equal(line, "id")) {
        if (equal(argument, "-u")) {
            metric(console, "", session->uid);
        } else if (equal(argument, "-g")) {
            metric(console, "", session->gid);
        } else if (*argument) {
            print_line(console, "Usage: id [-u|-g]");
        } else {
            vga_write(console, "uid=");
            number(console, session->uid);
            vga_putc(console, '(');
            vga_write(console, name);
            vga_write(console, ") gid=");
            number(console, session->gid);
            vga_putc(console, '(');
            vga_write(console, session->group);
            print_line(console, ")");
        }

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

        launch142(console,cwd,session->uid,line,argument);
    }

    return true;
}
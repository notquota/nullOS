#include "help.h"

struct help_entry {
    const char *category;
    const char *name;
    const char *usage;
    const char *description;
};

static const struct help_entry entries[] = {
    {"AST","ast","ast help [COMMAND]","Display the AST system command reference."},
    {"AST","ast","ast info | status | version","Display host information or live statistics."},
    {"AST","ast","ast net status | reconnect | check","Check eth0, DHCP and direct signed HTTPS."},
    {"AST","ast","ast drivers [list|status]","List built-ins and available checks."},
    {"AST","ast","ast pkg [list|status|info NAME]","Inspect local package records."},
    {"AST","ast","ast config [hostname|clock] [VALUE]","Read settings or change them as root."},
    {"AST","ast","ast update [--plan | --index]","Update apps and reboot after a verified kernel upgrade."},
    {"AST","ast","ast boot [status|stage]","Inspect VDI slots or retry the kernel update."},
    {"AST","ast","ast install|verify|remove NAME","Manage signed NPKG data files."},
    {"AST","ast","ast deps|installed|upgrade NAME","Inspect or update a package and dependencies."},
    {"Packages","pkg","pkg sync | pkg run FILE [--entry NAME] [ARGS]","Refresh or launch a signed /packages file."},
    {"Packages","pkg","FILE.npkg | FILE.deb | FILE.tar.gz | FILE.tar.xz | FILE.pkg.tar","Run a prepared package by name."},
    {"Files","format","format fat32|ntfs /root/NAME.img","Create a new 64 MiB image. No overwrite."},
    {"Processes","python","python [-1|-2] FILE.py","Run NPy scripts. Default Python 2 syntax subset."},
    {"Processes","program","NAME [ARGS]","Run /bin or a unique signed package executable as root."},
    {"Processes","lx","lx APP --out /root/NEW","Save a new file after successful exit."},
    {"Processes","lx","lx APP --tty","Allow terminal input and ANSI colors for 30s."},
    {"Tools","git","git help","Read signed release metadata and hash local files."},
    {"Text","gnano","gnano /root/NAME","Edit locally in NullEdit. ^O save, ^X exit."},
    {"Processes","lxinfo","lxinfo APP","Check a packaged Linux static PIE."},
    {"Processes","lx","lx APP [--file PATH]","Run via NullCompat with optional read-only input."},
    {"Processes","elfinfo","elfinfo APP","Check static or native PIE imports without running."},
    {"Processes","exec","exec APP [ARGS]","Launch a native program, wait and reap."},
    {"Processes","exec","exec nread --file PATH","Grant one read-only file snapshot and count bytes."},
    {"Text","nano","nano FILE","NullEdit: ^O save, ^X exit, ^W find. Root: /etc/nullos.conf"},
    {"Files","ls","ls [-la] [PATH]","List entries; -a includes dotfiles, -l shows modes."},
    {"Files","tree","tree [PATH]","Show nested directories and files."},
    {"Files","find","find PATH [NAME]","Print paths matching an exact name."},
    {"Files","du","du [PATH]","Sum visible logical file sizes in bytes."},
    {"Files","realpath","realpath PATH","Show the normalized path to an existing entry."},
    {"Files","file","file PATH","Identify a file from its first data block."},
    {"Files","mv","mv SRC DEST","Rename; cross-directory files up to 64 KiB."},
    {"Files","chmod","chmod MODE PATH","Set three octal mode digits (metadata only)."},
    {"Files","chown","chown UID PATH","Set numeric owner (metadata only)."},
    {
        "Files", "cd", "cd [PATH]",
        "Change the current directory."
    },
    {
        "Files", "pwd", "pwd",
        "Print the current directory."
    },
    {
        "Files", "mkdir", "mkdir PATH",
        "Create a directory."
    },
    {
        "Files", "touch", "touch PATH",
        "Create an empty file."
    },
    {
        "Files", "rm", "rm PATH",
        "Remove a file after confirmation."
    },
    {
        "Files", "rmdir", "rmdir PATH",
        "Remove an empty directory."
    },
    {
        "Files", "cp", "cp SOURCE DEST",
        "Copy a file (4 KiB maximum)."
    },
    {
        "Files", "stat", "stat PATH",
        "Display filesystem entry metadata."
    },
    {
        "Files", "df", "df",
        "Display filesystem storage usage."
    },
    {
        "Files", "fsck", "fsck",
        "Check filesystem integrity."
    },

    {
        "Text", "cat", "cat PATH",
        "Display the contents of a file."
    },
    {
        "Text", "echo", "echo TEXT",
        "Print text to the terminal."
    },
    {
        "Text", "write", "write PATH TEXT",
        "Create or replace a text file."
    },
    {
        "Text", "head", "head PATH",
        "Display the first ten lines."
    },
    {
        "Text", "tail", "tail PATH",
        "Display the last ten lines."
    },
    {
        "Text", "wc", "wc PATH",
        "Count lines, words and bytes."
    },
    {
        "Text", "edit", "edit PATH",
        "Open the NullEdit text editor."
    },

    {
        "System", "uname", "uname [-a]",
        "Display kernel and architecture information."
    },
    {
        "System", "hostname", "hostname [NAME]",
        "Display or change the hostname."
    },
    {
        "System", "clock", "clock [12|24]",
        "Configure the clock format."
    },
    {
        "System", "time", "time",
        "Display the real-time clock."
    },
    {
        "System", "settings", "settings",
        "Display system configuration."
    },

    {
        "Accounts", "whoami", "whoami",
        "Display the current username."
    },
    {"Accounts", "id", "id [-u|-g]", "Show user and primary group IDs."},
    {"Accounts", "groups", "groups", "Print the primary group name."},
    {"Accounts","su","su [NAME]","Switch session using the target password."},
    {"Accounts","sudo","sudo -l | sudo COMMAND","Run one permitted command as administrator."},
    {"Accounts","sudoers","sudoers list | grant NAME | revoke NAME","Manage delegated users as root."},
    {"Accounts","authlog","authlog","Display recent sign-in and delegation events."},
    {"Accounts","getent","getent passwd|group [NAME]","Show saved users or primary groups."},
    {"Accounts","groupadd","groupadd NAME","Create a group with an automatic GID."},
    {"Accounts","useradd","useradd NAME [GROUP]","Create a locked user and private home."},
    {"Accounts","userdel","userdel NAME","Remove a regular user; preserve all files."},
    {"Accounts","groupdel","groupdel GROUP","Remove an unused custom group."},
    {"Accounts","groupmod","groupmod -n NEW OLD","Rename a custom group without changing its ID."},
    {"Accounts","usermod","usermod -g GROUP USER","Change the primary group."},
    {"Accounts","usermod","usermod -aG|-rG GROUP USER","Add or remove supplementary membership."},
    {"Accounts","usermod","usermod -l NEW OLD","Rename an account; keep its existing home."},
    {"Accounts","usermod","usermod -m USER","Create a missing home for a legacy user."},
    {"Accounts","usermod","usermod -L|-U USER","Lock or unlock a user with a password and home."},
    {"Accounts","passwd","passwd USER | passwd -S USER","Set a regular user's password or inspect status."},
    {"Accounts","groups","groups USER","Show primary and supplementary groups."},
    {
        "Accounts", "account", "account [rename]",
        "Display or rename the root account."
    },
    {
        "Accounts", "passwd", "passwd",
        "Change the current account password."
    },
    {
        "Accounts", "logout", "logout",
        "End the current authenticated session."
    },

    {
        "Memory", "free", "free",
        "Display available memory."
    },
    {
        "Memory", "meminfo", "meminfo [pages|map|test]",
        "Display or test memory management."
    },
    {
        "Memory", "heapstat", "heapstat",
        "Display kernel heap statistics."
    },
    {
        "Memory", "heaptest", "heaptest",
        "Perform a heap self-test."
    },

    {
        "Drivers", "drivers", "drivers [list|status]",
        "Display built-in drivers and their status."
    },
    {
        "Drivers", "lsmod", "lsmod",
        "Display loadable module status."
    },

    {
        "Packages", "pkg", "pkg [help|list|status|info NAME]",
        "Inspect the package database."
    },

    {
        "Processes", "ps", "ps",
        "List native user tasks."
    },
    {
        "Processes", "spawn", "spawn PATH",
        "Load a native executable."
    },
    {
        "Processes", "run", "run",
        "Run ready native tasks."
    },
    {
        "Processes", "kill", "kill UTID",
        "Stop a native task."
    },
    {
        "Processes", "reap", "reap UTID",
        "Release an exited task."
    },

    {
        "Terminal", "clear", "clear",
        "Clear the terminal and scrollback."
    },
    {
        "Terminal", "help", "help [CATEGORY|COMMAND]",
        "Display command documentation."
    }
};

static char lowercase(char c)
{
    if (c >= 'A' && c <= 'Z')
        return c + ('a' - 'A');

    return c;
}

static int equals(
    const char *a,
    const char *b
)
{
    while (*a && lowercase(*a) == lowercase(*b)) {
        ++a;
        ++b;
    }

    return lowercase(*a) == lowercase(*b);
}

static void line(
    struct vga_console *console,
    const char *text
)
{
    vga_write(console, text);
    vga_putc(console, '\n');
}

void shell_help(
    struct vga_console *console,
    const char *filter
)
{
    uint8_t previous_color = console->color;

    const char *previous_category = "";
    unsigned shown = 0;

    vga_set_color(
        console,
        VGA_LIGHT_CYAN,
        VGA_BLACK
    );

    line(console, "NullOS Command Reference");

    vga_set_color(
        console,
        VGA_LIGHT_GREY,
        VGA_BLACK
    );

    line(
        console,
        "Page Up / Page Down: scroll"
    );

    line(
        console,
        "Usage: help [CATEGORY|COMMAND]"
    );

    unsigned count =
        sizeof(entries) / sizeof(entries[0]);

    for (unsigned i = 0; i < count; ++i) {
        const struct help_entry *entry =
            &entries[i];

        if (*filter &&
            !equals(filter, entry->category) &&
            !equals(filter, entry->name)) {
            continue;
        }

        if (!equals(
            previous_category,
            entry->category
        )) {
            vga_putc(console, '\n');

            vga_set_color(
                console,
                VGA_LIGHT_CYAN,
                VGA_BLACK
            );

            line(console, entry->category);

            previous_category = entry->category;
        }

        vga_set_color(
            console,
            VGA_WHITE,
            VGA_BLACK
        );

        vga_write(console, "  ");
        line(console, entry->usage);

        vga_set_color(
            console,
            VGA_LIGHT_GREY,
            VGA_BLACK
        );

        vga_write(console, "    ");
        line(console, entry->description);

        ++shown;
    }

    if (!shown)
        line(console, "Unknown category or command.");

    console->color = previous_color;

    vga_putc(console, '\n');
}
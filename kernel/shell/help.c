#include "help.h"

struct help_entry {
    const char *category;
    const char *name;
    const char *usage;
    const char *description;
};

static const struct help_entry entries[] = {
    {
        "Files", "ls", "ls [PATH]",
        "List files and directories."
    },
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
    {
        "Accounts", "id", "id",
        "Display user and group identifiers."
    },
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
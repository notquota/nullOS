#include "startup.h"
#include "log.h"
#include "../drivers/ata.h"

static bool starts_with(
    const char *text,
    const char *prefix
)
{
    while (*prefix) {
        if (*text++ != *prefix++)
            return false;
    }

    return true;
}

void startup_run(
    struct vga_console *console,
    const struct startup_step *steps,
    size_t count
)
{
    for (size_t i = 0; i < count; ++i) {

        bool ok = steps[i].run();

        vga_set_color(
            console,
            VGA_LIGHT_GREY,
            VGA_BLACK
        );

        vga_putc(console, '[');

        vga_set_color(
            console,
            ok ? VGA_LIGHT_GREEN : VGA_LIGHT_RED,
            VGA_BLACK
        );

        vga_write(
            console,
            ok ? "  OK  " : "FAILED"
        );

        vga_set_color(
            console,
            VGA_LIGHT_GREY,
            VGA_BLACK
        );

        vga_write(console, "] ");
        vga_write(console, steps[i].name);
        vga_putc(console, '\n');

        if (!ok) {

            if (
                steps[i].run == ata_init ||
                starts_with(
                    steps[i].name,
                    "Detected IDE disk"
                )
            ) {
                kernel_log(
                    console,
                    LOG_ERROR,
                    "ATA diagnostic v2"
                );

                kernel_log(
                    console,
                    LOG_ERROR,
                    ata_last_error()
                );
            }

            console_panic(
                console,
                steps[i].name
            );
        }
    }
}
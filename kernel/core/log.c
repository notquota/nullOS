#include "log.h"

void kernel_log(
    struct vga_console *console,
    enum log_level level,
    const char *message
)
{
    uint8_t previous = console->color;

    const char *prefix;
    enum vga_color color;

    switch (level) {
        case LOG_INFO:
            prefix = "[INFO] ";
            color = VGA_LIGHT_GREEN;
            break;

        case LOG_WARN:
            prefix = "[WARN] ";
            color = VGA_YELLOW;
            break;

        case LOG_ERROR:
            prefix = "[ERROR] ";
            color = VGA_LIGHT_RED;
            break;

        default:
            prefix = "[LOG] ";
            color = VGA_LIGHT_GREY;
            break;
    }

    vga_set_color(console, color, VGA_BLACK);
    vga_write(console, prefix);

    vga_set_color(console, VGA_LIGHT_GREY, VGA_BLACK);
    vga_write(console, message);
    vga_putc(console, '\n');

    console->color = previous;
}

_Noreturn void console_panic(
    struct vga_console *console,
    const char *reason
)
{
    // Disable maskable interrupts.
    __asm__ volatile ("cli" ::: "memory");

    vga_set_color(console, VGA_LIGHT_RED, VGA_BLACK);

    vga_write(console, "\n[PANIC] ");
    vga_write(console, reason);
    vga_putc(console, '\n');

    vga_set_color(console, VGA_LIGHT_GREY, VGA_BLACK);

    vga_write(console, "System halted. Restart NullOS.\n");

    // Halt execution indefinitely.
    for (;;) {
        __asm__ volatile ("hlt" ::: "memory");
    }
}
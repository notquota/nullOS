#include "vga.h"

enum {
    VGA_WIDTH = 80,
    VGA_HEIGHT = 25
};

#define VGA_BUFFER ((volatile uint16_t *)0xb8000)

static uint16_t cell(
    const struct vga_console *console,
    char character
)
{
    return ((uint16_t)console->color << 8)
        | (uint8_t)character;
}

void vga_set_color(
    struct vga_console *console,
    enum vga_color foreground,
    enum vga_color background
)
{
    console->color = (foreground & 15)
        | ((background & 7) << 4);
}

void vga_clear(struct vga_console *console)
{
    for (unsigned i = 0;
         i < VGA_WIDTH * VGA_HEIGHT;
         ++i) {
        VGA_BUFFER[i] = cell(console, ' ');
    }

    console->row = 0;
    console->column = 0;
}

void vga_init(struct vga_console *console)
{
    vga_set_color(console, VGA_LIGHT_GREY, VGA_BLACK);
    vga_clear(console);
}

static void newline(struct vga_console *console)
{
    console->column = 0;

    if (++console->row < VGA_HEIGHT) {
        return;
    }

    // Move every existing line up by one row.
    for (unsigned i = 0;
         i < VGA_WIDTH * (VGA_HEIGHT - 1);
         ++i) {
        VGA_BUFFER[i] = VGA_BUFFER[i + VGA_WIDTH];
    }

    // Clear the bottom row.
    for (unsigned i = VGA_WIDTH * (VGA_HEIGHT - 1);
         i < VGA_WIDTH * VGA_HEIGHT;
         ++i) {
        VGA_BUFFER[i] = cell(console, ' ');
    }

    console->row = VGA_HEIGHT - 1;
}

void vga_putc(
    struct vga_console *console,
    char character
)
{
    if (character == '\n') {
        newline(console);
        return;
    }

    if (character == '\r') {
        console->column = 0;
        return;
    }

    unsigned position =
        console->row * VGA_WIDTH + console->column;

    VGA_BUFFER[position] = cell(console, character);

    if (++console->column == VGA_WIDTH) {
        newline(console);
    }
}

void vga_write(
    struct vga_console *console,
    const char *text
)
{
    while (*text) {
        vga_putc(console, *text++);
    }
}
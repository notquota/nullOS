#ifndef NULLOS_VGA_H
#define NULLOS_VGA_H

#include <stdint.h>

enum vga_color {
    VGA_BLACK,
    VGA_BLUE,
    VGA_GREEN,
    VGA_CYAN,
    VGA_RED,
    VGA_MAGENTA,
    VGA_BROWN,
    VGA_LIGHT_GREY,
    VGA_DARK_GREY,
    VGA_LIGHT_BLUE,
    VGA_LIGHT_GREEN,
    VGA_LIGHT_CYAN,
    VGA_LIGHT_RED,
    VGA_LIGHT_MAGENTA,
    VGA_YELLOW,
    VGA_WHITE
};

struct vga_console {
    unsigned row;
    unsigned column;
    uint8_t color;
};

void vga_init(struct vga_console *console);
void vga_clear(struct vga_console *console);

void vga_set_color(
    struct vga_console *console,
    enum vga_color foreground,
    enum vga_color background
);

void vga_putc(
    struct vga_console *console,
    char character
);

void vga_write(
    struct vga_console *console,
    const char *text
);

void vga_scroll(
    struct vga_console *console,
    int lines
);

void vga_progress10(struct vga_console *,const char *,const char *);
void vga_live(struct vga_console *console);

void vga_backspace(
    struct vga_console *console
);

#endif
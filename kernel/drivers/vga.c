#include "vga.h"
#include "../arch/x86_64/io.h"

enum {
    WIDTH = 80,
    HEIGHT = 25,
    HISTORY_ROWS = 512
};

#define VIDEO ((volatile uint16_t *)0xb8000)
#define DATA __attribute__((section(".data")))

static uint16_t history[HISTORY_ROWS][WIDTH]
    DATA = {0};

static unsigned oldest DATA = 0;
static unsigned used DATA = HEIGHT;
static unsigned offset DATA = 0;

static uint16_t cell(
    const struct vga_console *console,
    char character
)
{
    return ((uint16_t)console->color << 8)
        | (uint8_t)character;
}

static uint16_t *row_at(unsigned row)
{
    return history[
        (oldest + row) % HISTORY_ROWS
    ];
}

static void crtc(
    uint8_t index,
    uint8_t value
)
{
    outb(0x3d4, index);
    outb(0x3d5, value);
}

static void update_cursor(
    const struct vga_console *console
)
{
    crtc(0x0a, offset ? 0x20 : 14);

    if (!offset) {
        unsigned position =
            console->row * WIDTH
            + console->column;

        crtc(0x0e, position >> 8);
        crtc(0x0f, position & 0xff);
    }
}

static void render(
    const struct vga_console *console
)
{
    unsigned first =
        used - HEIGHT - offset;

    for (unsigned y = 0; y < HEIGHT; ++y) {
        for (unsigned x = 0; x < WIDTH; ++x) {
            VIDEO[y * WIDTH + x] =
                row_at(first + y)[x];
        }
    }

    update_cursor(console);
}

void vga_set_color(
    struct vga_console *console,
    enum vga_color foreground,
    enum vga_color background
)
{
    console->color =
        (foreground & 15)
        | ((background & 7) << 4);
}

void vga_clear(struct vga_console *console)
{
    oldest = 0;
    offset = 0;
    used = HEIGHT;

    console->row = 0;
    console->column = 0;

    for (unsigned y = 0; y < HISTORY_ROWS; ++y) {
        for (unsigned x = 0; x < WIDTH; ++x) {
            history[y][x] = cell(console, ' ');
        }
    }

    render(console);
}

void vga_init(struct vga_console *console)
{
    vga_set_color(
        console,
        VGA_LIGHT_GREY,
        VGA_BLACK
    );

    crtc(0x0c, 0);
    crtc(0x0d, 0);
    crtc(0x0b, 15);

    vga_clear(console);
}

void vga_scroll(
    struct vga_console *console,
    int lines
)
{
    unsigned limit = used - HEIGHT;
    int next = (int)offset + lines;

    if (next < 0)
        next = 0;

    if ((unsigned)next > limit)
        next = (int)limit;

    offset = (unsigned)next;

    render(console);
}

void vga_live(struct vga_console *console)
{
    if (offset) {
        offset = 0;
        render(console);
    }
}

static void newline(
    struct vga_console *console
)
{
    console->column = 0;

    if (++console->row < HEIGHT)
        return;

    console->row = HEIGHT - 1;

    if (used < HISTORY_ROWS) {
        ++used;
    } else {
        oldest =
            (oldest + 1) % HISTORY_ROWS;
    }

    uint16_t *bottom = row_at(used - 1);

    for (unsigned x = 0; x < WIDTH; ++x)
        bottom[x] = cell(console, ' ');

    render(console);
}

void vga_backspace(
    struct vga_console *console
)
{
    vga_live(console);

    if (console->column) {
        --console->column;
    } else if (console->row) {
        --console->row;
        console->column = WIDTH - 1;
    } else {
        return;
    }

    uint16_t value = cell(console, ' ');

    row_at(
        used - HEIGHT + console->row
    )[console->column] = value;

    VIDEO[
        console->row * WIDTH
        + console->column
    ] = value;

    update_cursor(console);
}

void vga_putc(
    struct vga_console *console,
    char character
)
{
    vga_live(console);

    if (character == '\n') {
        newline(console);

    } else if (character == '\r') {
        console->column = 0;

    } else if (character == '\t') {
        unsigned count =
            8 - console->column % 8;

        while (count--)
            vga_putc(console, ' ');

        return;

    } else if (character == '\b') {
        vga_backspace(console);
        return;

    } else {
        uint16_t value =
            cell(console, character);

        row_at(
            used - HEIGHT + console->row
        )[console->column] = value;

        VIDEO[
            console->row * WIDTH
            + console->column
        ] = value;

        if (++console->column == WIDTH)
            newline(console);
    }

    update_cursor(console);
}

void vga_write(
    struct vga_console *console,
    const char *text
)
{
    while (*text)
        vga_putc(console, *text++);
}

/* Alternate screen without appending file contents to shell history. */
void vga_overlay(const struct vga_console *c,const uint16_t *pixels,unsigned y,unsigned x)
{
    if(!pixels){render(c);return;}
    if(x>=WIDTH || y>=HEIGHT) return;
    for(unsigned i=0;i<WIDTH*HEIGHT;i++) VIDEO[i]=pixels[i];
    struct vga_console loc=*c;
    loc.row=y;loc.column=x;
    update_cursor(&loc);
}

/* Replace two reserved rows in the live view and scrollback without
 * advancing the cursor or reprinting previous percentages. */
void vga_progress10(struct vga_console *c,const char *first,const char *second)
{
    if(!c || !c->row || c->row>=HEIGHT) return;
    vga_live(c);
    for(unsigned i=0;i<2;i++){
        unsigned y=c->row+i-1;
        uint16_t *row=row_at(used-HEIGHT+y);
        const char *s=i?second:first;
        for(unsigned x=0;x<WIDTH;x++){
            uint16_t value=cell(c,*s?*s++:' ');
            if(value!=row[x]) VIDEO[y*WIDTH+x]=row[x]=value;
        }
    }
}

#include "legacy.h"
#include "../arch/x86_64/io.h"

static void pic_write(uint16_t port, uint8_t value)
{
    outb(port, value);
    io_wait();
}

bool pic_init(void)
{
    // Mask all hardware interrupts during initialization.
    pic_write(0x21, 0xff);
    pic_write(0xa1, 0xff);

    // Begin initialization.
    pic_write(0x20, 0x11);
    pic_write(0xa0, 0x11);

    // Remap hardware interrupt vectors.
    pic_write(0x21, 0x20);
    pic_write(0xa1, 0x28);

    // Configure the cascade connection.
    pic_write(0x21, 0x04);
    pic_write(0xa1, 0x02);

    // Enable 8086 mode.
    pic_write(0x21, 0x01);
    pic_write(0xa1, 0x01);

    // Keep interrupts masked until drivers are ready.
    pic_write(0x21, 0xff);
    pic_write(0xa1, 0xff);

    return inb(0x21) == 0xff
        && inb(0xa1) == 0xff;
}

void pic_enable_timer_keyboard(void)
{
    // Enable IRQ0 (timer) and IRQ1 (keyboard).
    outb(0x21, 0xfc);
    outb(0xa1, 0xff);
}
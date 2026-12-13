#include "legacy.h"
#include "mouse.h"
#include "../arch/x86_64/io.h"

static void pic_write(
    uint16_t port,
    uint8_t value
)
{
    outb(port, value);
    io_wait();
}

bool pic_init(void)
{
    /* Mask all interrupts. */

    pic_write(0x21, 0xff);
    pic_write(0xa1, 0xff);

    /* Initialize both controllers. */

    pic_write(0x20, 0x11);
    pic_write(0xa0, 0x11);

    /* Remap interrupt vectors. */

    pic_write(0x21, 0x20);
    pic_write(0xa1, 0x28);

    /* Configure cascade. */

    pic_write(0x21, 0x04);
    pic_write(0xa1, 0x02);

    /* Configure 8086 mode. */

    pic_write(0x21, 0x01);
    pic_write(0xa1, 0x01);

    /* Keep interrupts masked during startup. */

    pic_write(0x21, 0xff);
    pic_write(0xa1, 0xff);

    return inb(0x21) == 0xff
        && inb(0xa1) == 0xff;
}

void pic_enable_timer_keyboard(void)
{
    if (mouse_available()) {
        /*
         * Master:
         * IRQ0 - Timer
         * IRQ1 - Keyboard
         * IRQ2 - Slave cascade
         *
         * Slave:
         * IRQ12 - Mouse
         */

        outb(0xa1, 0xef);
        outb(0x21, 0xf8);

    } else {
        /* Timer and keyboard only. */

        outb(0xa1, 0xff);
        outb(0x21, 0xfc);
    }
}
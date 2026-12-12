#include "legacy.h"

#include "../arch/x86_64/io.h"
#include "../arch/x86_64/tables.h"

static volatile uint64_t ticks
    __attribute__((section(".data"))) = 0;


/* Account for one timer interrupt. */

void timer_tick_eoi(void)
{
    ++ticks;

    outb(0x20, 0x20);
}


/* Kernel-mode timer interrupt. */

__attribute__((interrupt))
static void timer_interrupt(
    struct interrupt_frame *frame
)
{
    (void)frame;

    timer_tick_eoi();
}


/* Initialize PIT channel zero. */

bool timer_init(void)
{
    const uint16_t divisor = 11932;

    ticks = 0;

    idt_set_handler(
        0x20,
        (uintptr_t)timer_interrupt
    );

    outb(0x43, 0x34);

    outb(
        0x40,
        (uint8_t)divisor
    );

    outb(
        0x40,
        (uint8_t)(divisor >> 8)
    );

    return true;
}


/* Retrieve the system tick counter. */

uint64_t timer_ticks(void)
{
    return ticks;
}
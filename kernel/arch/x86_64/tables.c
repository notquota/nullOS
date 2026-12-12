#include <stdint.h>

#include "tables.h"
#include "../../core/log.h"

struct __attribute__((packed)) table_pointer {
    uint16_t limit;
    uint64_t base;
};

struct __attribute__((packed)) idt_gate {
    uint16_t offset_low;
    uint16_t selector;
    uint8_t ist;
    uint8_t attributes;
    uint16_t offset_middle;
    uint32_t offset_high;
    uint32_t reserved;
};

_Static_assert(
    sizeof(struct table_pointer) == 10,
    "Invalid table pointer"
);

_Static_assert(
    sizeof(struct idt_gate) == 16,
    "Invalid IDT gate"
);

static const uint64_t gdt[]
    __attribute__((aligned(8))) = {
        0,
        0x00af9b000000ffffULL,
        0x00cf93000000ffffULL
};

static struct idt_gate idt[256]
    __attribute__((section(".data"), aligned(16))) = {0};

extern void gdt_load(
    const struct table_pointer *pointer
);

extern void unhandled_interrupt_entry(void);

bool gdt_init(void)
{
    struct table_pointer pointer = {
        .limit = sizeof(gdt) - 1,
        .base = (uintptr_t)gdt
    };

    struct table_pointer active;

    uint16_t cs;
    uint16_t ss;

    gdt_load(&pointer);

    __asm__ volatile ("sgdt %0" : "=m"(active));
    __asm__ volatile ("mov %%cs, %0" : "=r"(cs));
    __asm__ volatile ("mov %%ss, %0" : "=r"(ss));

    return active.base == pointer.base
        && active.limit == pointer.limit
        && cs == 0x08
        && ss == 0x10;
}

void idt_set_handler(
    uint8_t vector,
    uintptr_t address
)
{
    idt[vector] = (struct idt_gate) {
        .offset_low = (uint16_t)address,
        .selector = 0x08,
        .ist = 0,
        .attributes = 0x8e,
        .offset_middle = (uint16_t)(address >> 16),
        .offset_high = (uint32_t)(address >> 32),
        .reserved = 0
    };
}

bool idt_init(void)
{
    uintptr_t address =
        (uintptr_t)unhandled_interrupt_entry;

    for (unsigned i = 0; i < 256; ++i) {
        idt_set_handler((uint8_t)i, address);
    }

    struct table_pointer pointer = {
        .limit = sizeof(idt) - 1,
        .base = (uintptr_t)idt
    };

    struct table_pointer active;

    __asm__ volatile (
        "lidt %0"
        :
        : "m"(pointer)
        : "memory"
    );

    __asm__ volatile (
        "sidt %0"
        : "=m"(active)
    );

    return active.base == pointer.base
        && active.limit == pointer.limit;
}

_Noreturn void cpu_unhandled_interrupt(void)
{
    struct vga_console console = {
        .row = 23,
        .column = 0,
        .color = 0x07
    };

    console_panic(
        &console,
        "Unhandled CPU interrupt or exception"
    );
}
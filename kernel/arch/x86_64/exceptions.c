#include "exceptions.h"
#include "tables.h"

#include <stddef.h>

extern const uintptr_t nullos_exception_stubs[32];

static const char *const names[32] = {
    "Divide Error",
    "Debug",
    "NMI",
    "Breakpoint",
    "Overflow",
    "BOUND Range Exceeded",
    "Invalid Opcode",
    "Device Not Available",
    "Double Fault",
    "Reserved",
    "Invalid TSS",
    "Segment Not Present",
    "Stack Fault",
    "General Protection Fault",
    "Page Fault",
    "Reserved",
    "x87 Floating Point Exception",
    "Alignment Check",
    "Machine Check",
    "SIMD Floating Point Exception",
    "Virtualization Exception",
    "Control Protection",
    "Reserved",
    "Reserved",
    "Reserved",
    "Reserved",
    "Reserved",
    "Reserved",
    "Hypervisor Injection",
    "VMM Communication",
    "Security Exception",
    "Reserved"
};

struct panic_screen {
    unsigned row;
    unsigned col;
};

static volatile uint16_t *const video =
    (volatile uint16_t *)(uintptr_t)0xb8000;


/* Panic console */

static void put(
    struct panic_screen *s,
    char ch,
    uint8_t color
)
{
    if (ch == '\n') {
        ++s->row;
        s->col = 0;
        return;
    }

    if (s->row >= 25)
        return;

    video[s->row * 80 + s->col] =
        (uint16_t)((uint16_t)color << 8) |
        (uint8_t)ch;

    if (++s->col == 80) {
        s->col = 0;
        ++s->row;
    }
}

static void write(
    struct panic_screen *s,
    const char *str,
    uint8_t color
)
{
    while (*str && s->row < 25)
        put(s, *str++, color);
}

static void field(
    struct panic_screen *s,
    const char *label,
    uint64_t value
)
{
    static const char digits[] =
        "0123456789abcdef";

    write(s, label, 0x07);
    write(s, "0x", 0x0f);

    for (int shift = 60; shift >= 0; shift -= 4) {
        put(
            s,
            digits[(value >> shift) & 15u],
            0x0f
        );
    }

    put(s, '\n', 0x07);
}


/* Initialize panic display */

static void begin(struct panic_screen *s)
{
    __asm__ volatile(
        "cli; cld"
        ::: "memory", "cc"
    );

    for (unsigned i = 0; i < 80u * 25u; ++i)
        video[i] = 0x0720;

    s->row = 0;
    s->col = 0;

    write(
        s,
        "NullOS - KERNEL PANIC\n\n",
        0x0c
    );
}


/* Halt the processor */

static _Noreturn void halt(
    struct panic_screen *s
)
{
    write(
        s,
        "\nSystem halted. Restart the machine.\n",
        0x07
    );

    for (;;) {
        __asm__ volatile(
            "cli; hlt"
            ::: "memory"
        );
    }
}


/* Register CPU exceptions */

void exceptions_install(void)
{
    for (unsigned i = 0; i < 32; ++i) {

        idt_set_handler(
            (uint8_t)i,
            nullos_exception_stubs[i]
        );
    }
}


/* General kernel panic */

_Noreturn void kernel_panic(
    const char *message
)
{
    struct panic_screen s;

    begin(&s);

    write(
        &s,
        message ? message : "Unknown kernel error",
        0x0c
    );

    put(&s, '\n', 0x07);

    halt(&s);
}


/* CPU exception dispatcher */

_Noreturn void exception_dispatch(
    uint64_t vector,
    uint64_t error,
    uint64_t rip,
    uint64_t cr2,
    uint64_t cs,
    uint64_t rflags
)
{
    struct panic_screen s;

    begin(&s);

    write(
        &s,
        vector < 32
            ? names[vector]
            : "Unknown exception",
        0x0c
    );

    write(&s, "\n\n", 0x07);

    field(&s, "Vector: ", vector);
    field(&s, "Error:  ", error);
    field(&s, "RIP:    ", rip);
    field(&s, "CS:     ", cs);
    field(&s, "RFLAGS: ", rflags);


    /* Specialized page-fault diagnostics */

    if (vector == 14) {

        field(&s, "CR2:    ", cr2);

        write(&s, "\nCause: ", 0x0c);

        write(
            &s,
            (error & 16)
                ? "Instruction fetch"
                : (error & 2)
                    ? "Write"
                    : "Read",
            0x0c
        );

        write(
            &s,
            (error & 1)
                ? " - protection violation\n"
                : " - non-present page\n",
            0x0c
        );

        write(
            &s,
            (error & 4)
                ? "User access\n"
                : "Supervisor access\n",
            0x07
        );

        if (error & 8) {
            write(
                &s,
                "Reserved page-table bit set\n",
                0x0c
            );
        }
    }

    halt(&s);
}
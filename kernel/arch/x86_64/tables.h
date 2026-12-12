#ifndef NULLOS_X86_TABLES_H
#define NULLOS_X86_TABLES_H

#include <stdbool.h>
#include <stdint.h>

bool gdt_init(void);
bool idt_init(void);

void idt_set_handler(
    uint8_t vector,
    uintptr_t address
);

#endif
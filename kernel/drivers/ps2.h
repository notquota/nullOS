#ifndef NULLOS_PS2_H
#define NULLOS_PS2_H

#include <stdbool.h>
#include <stdint.h>

bool ps2_write(
    uint16_t port,
    uint8_t value
);

bool ps2_read(
    bool auxiliary,
    uint8_t *value
);

bool ps2_command(
    bool auxiliary,
    uint8_t command
);

void ps2_enqueue(char event);

#endif
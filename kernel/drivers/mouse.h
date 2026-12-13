#ifndef NULLOS_MOUSE_H
#define NULLOS_MOUSE_H

#include <stdbool.h>
#include <stdint.h>

bool mouse_prepare(void);

bool mouse_start(void);

bool mouse_available(void);

bool mouse_has_wheel(void);

void mouse_receive(uint8_t byte);

void mouse_reset_packet(void);

#endif
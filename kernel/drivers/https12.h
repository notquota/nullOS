#pragma once
#include <stdint.h>
const char *origin12(void);
const char *https12_get(const char *,uint8_t *,unsigned,unsigned *);
const char *https12_start(const char *,unsigned);
const char *https12_part(uint8_t *,unsigned);
void https12_close(void);
unsigned speed12(void);
unsigned tls_error12(void);

int https_seed22(const char *hex);

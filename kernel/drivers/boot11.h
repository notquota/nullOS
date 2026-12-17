#pragma once
#include <stdint.h>
#include <stdbool.h>
typedef bool (*pull11)(void *,unsigned,unsigned,uint8_t *,unsigned);
typedef void (*progress11)(void *,const char *,unsigned);
typedef struct {
    unsigned running,revision[2];
} Boot11;
bool boot_info11(Boot11 *);
bool boot_vdi11(void);
const char *boot_stage11(const uint8_t *,unsigned,pull11,progress11,void *,bool *);

const char *boot_fallback12(unsigned *slot);
bool ata_sync12(void);

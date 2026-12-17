#pragma once
#include <stdint.h>
#include <stdbool.h>
enum {CAT_MAX=8+16*64+256, ITEM_MAX=262144};
void sha713(const uint8_t *,unsigned,uint8_t [32]);
bool feed_signature141(const uint8_t *data,unsigned n);
bool catalog_ok(const uint8_t *data,unsigned n);
bool payload_ok(const uint8_t *row,const uint8_t *data,unsigned n);
static inline unsigned be713(const uint8_t *p)
{
    return (unsigned)p[0]<<24 | (unsigned)p[1]<<16 | (unsigned)p[2]<<8 | p[3];
}

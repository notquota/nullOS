#ifndef NULLOS_PHYSMAP_H
#define NULLOS_PHYSMAP_H

#include <stdbool.h>
#include <stdint.h>

#define PHYSMAP_ADDRESS 0x5000u
#define PHYSMAP_MAGIC   0x30323845u
#define PHYSMAP_VERSION 1u
#define PHYSMAP_MAX     128u

struct phys_region {
    uint64_t base;
    uint64_t length;

    uint32_t type;
    uint32_t attributes;
};

struct phys_map {
    uint32_t magic;
    uint32_t count;
    uint32_t version;
    uint32_t reserved;

    struct phys_region regions[PHYSMAP_MAX];
};

struct phys_stats {
    uint64_t usable;
    uint64_t reserved;
    uint64_t highest_address;
};

const volatile struct phys_map *physmap_boot(void);

bool physmap_valid(
    const volatile struct phys_map *map
);

bool physmap_measure(
    const volatile struct phys_map *map,
    struct phys_stats *out
);

const char *physmap_type(uint32_t type);

#endif
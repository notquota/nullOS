#include "physmap.h"

#include <stddef.h>

_Static_assert(
    sizeof(struct phys_region) == 24,
    "E820 entry layout"
);

_Static_assert(
    offsetof(struct phys_map, regions) == 16,
    "E820 header layout"
);

const volatile struct phys_map *physmap_boot(void)
{
    return (const volatile struct phys_map *)
        (uintptr_t)PHYSMAP_ADDRESS;
}

bool physmap_valid(
    const volatile struct phys_map *map
)
{
    if (
        !map ||
        map->magic != PHYSMAP_MAGIC ||
        map->version != PHYSMAP_VERSION ||
        map->reserved ||
        !map->count ||
        map->count > PHYSMAP_MAX
    ) {
        return false;
    }

    bool any = false;

    for (uint32_t i = 0; i < map->count; ++i) {
        const volatile struct phys_region *r =
            &map->regions[i];

        if (!(r->attributes & 1u) || !r->length)
            continue;

        if (r->length > UINT64_MAX - r->base)
            return false;

        any = true;
    }

    return any;
}

bool physmap_measure(
    const volatile struct phys_map *map,
    struct phys_stats *out
)
{
    if (!out)
        return false;

    *out = (struct phys_stats){0};

    if (!physmap_valid(map))
        return false;

    uint64_t cursor = 0;

    for (;;) {
        uint64_t next = UINT64_MAX;

        bool found = false;
        bool usable = false;
        bool reserved = false;

        for (uint32_t i = 0; i < map->count; ++i) {
            const volatile struct phys_region *r =
                &map->regions[i];

            if (!(r->attributes & 1u) || !r->length)
                continue;

            uint64_t start = r->base;
            uint64_t end = start + r->length;

            if (
                start > cursor &&
                (!found || start < next)
            ) {
                next = start;
                found = true;
            }

            if (
                end > cursor &&
                (!found || end < next)
            ) {
                next = end;
                found = true;
            }

            if (
                start <= cursor &&
                cursor < end
            ) {
                if (
                    r->type == 1 &&
                    !(r->attributes & 2u)
                ) {
                    usable = true;
                } else {
                    reserved = true;
                }
            }
        }

        if (!found)
            break;

        uint64_t span = next - cursor;

        /*
         * Reserved memory takes priority over
         * overlapping usable memory descriptors.
         */

        if (reserved)
            out->reserved += span;

        else if (usable)
            out->usable += span;

        out->highest_address = next;

        cursor = next;
    }

    return true;
}

const char *physmap_type(uint32_t type)
{
    switch (type) {
        case 1:
            return "Usable";

        case 2:
            return "Reserved";

        case 3:
            return "ACPI reclaimable";

        case 4:
            return "ACPI NVS";

        case 5:
            return "Bad memory";

        default:
            return "Other/reserved";
    }
}
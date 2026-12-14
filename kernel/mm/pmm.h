#ifndef NULLOS_PMM_H
#define NULLOS_PMM_H

#include "physmap.h"

#define PMM_PAGE_SIZE UINT64_C(4096)

#define PMM_ADDRESS_LIMIT \
    (UINT64_C(1) * 1024 * 1024 * 1024)

#define PMM_PAGE_COUNT \
    (PMM_ADDRESS_LIMIT / PMM_PAGE_SIZE)

struct pmm_stats {
    uint64_t managed_pages;
    uint64_t free_pages;
    uint64_t allocated_pages;
    uint64_t protected_end;
};

bool pmm_init(
    const volatile struct phys_map *map,
    uint64_t protected_end
);

bool pmm_ready(void);

bool pmm_alloc_page(uint64_t *address);

bool pmm_run11(unsigned count,uint64_t *address);

bool pmm_free_page(uint64_t address);

bool pmm_get_stats(
    struct pmm_stats *out
);

bool pmm_self_test(void);

#endif
#ifndef NULLOS_PAGING_H
#define NULLOS_PAGING_H

#include <stdbool.h>
#include <stdint.h>

#define PAGING_HEAP_BASE UINT64_C(0xffffc00000000000)

#define PAGING_HEAP_PAGES 512u
#define PAGING_PAGE_SIZE 4096u

/*
 * Requires NX support, initialized PMM,
 * and verified writable identity-mapped
 * boot tables and kernel image.
 */

bool paging_init(void);

bool paging_ready(void);

bool paging_map(
    unsigned index,
    uint64_t physical
);

bool paging_unmap(
    unsigned index,
    uint64_t *physical
);

void *paging_address(unsigned index);

#endif
#ifndef NULLOS_VMM_H
#define NULLOS_VMM_H

#include <stdbool.h>
#include <stdint.h>

#define VMM_PAGE_SIZE UINT64_C(4096)
#define VMM_TABLE_COUNT 32u

#define VMM_WRITABLE 2u
#define VMM_USER 4u

typedef uint64_t vmm_space_t;

struct vmm_stats {
    unsigned spaces;
    unsigned used_tables;
    unsigned free_tables;
};

uintptr_t vmm_pool_address(void);

bool vmm_init(uint64_t pool_physical);
bool vmm_ready(void);

bool vmm_create(vmm_space_t *space);
bool vmm_destroy(vmm_space_t space);

bool vmm_root(
    vmm_space_t space,
    uint64_t *physical
);

bool vmm_map(
    vmm_space_t space,
    uint64_t virtual_address,
    uint64_t physical,
    unsigned flags
);

bool vmm_unmap(
    vmm_space_t space,
    uint64_t virtual_address
);

bool vmm_translate(
    vmm_space_t space,
    uint64_t virtual_address,
    uint64_t *physical,
    unsigned *flags
);

bool vmm_get_stats(struct vmm_stats *out);
bool vmm_self_test(void);

#endif
#ifndef NULLOS_NULLFS_H
#define NULLOS_NULLFS_H

#include <stdbool.h>
#include <stdint.h>

#define NULLFS_BLOCK_SIZE 4096u
#define NULLFS_VERSION 1u

struct nullfs_volume {
    uint32_t blocks;
    uint32_t bitmap_start;
    uint32_t bitmap_blocks;
    uint32_t root_block;
    uint32_t first_data_block;
};

/* Filesystem management */

bool nullfs_mount(void);

bool nullfs_get_volume(
    struct nullfs_volume *volume
);

/* Block allocation */

bool nullfs_alloc_block(
    uint32_t *block
);

bool nullfs_free_block(
    uint32_t block
);

bool nullfs_free_count(
    uint32_t *count
);

/* Block operations */

bool nullfs_read_block(
    uint32_t block,
    void *buffer
);

bool nullfs_write_block(
    uint32_t block,
    const void *buffer
);

#endif
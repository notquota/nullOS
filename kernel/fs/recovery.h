#ifndef NULLOS_RECOVERY_H
#define NULLOS_RECOVERY_H

#include <stdbool.h>
#include <stdint.h>

struct nullfs_fsck_report {
    uint32_t referenced_blocks;
    uint32_t free_blocks;
    uint32_t orphan_blocks;
    uint32_t reclaimed_blocks;
};

bool nullfs_fsck(
    bool repair,
    struct nullfs_fsck_report *report
);

#endif
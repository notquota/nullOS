#ifndef NULLOS_USER_SPACE_H
#define NULLOS_USER_SPACE_H

#include "user_task.h"

/*
 * Physical memory manager adapter.
 *
 * alloc:
 *     Allocate one physical 4 KiB page.
 *
 * release:
 *     Release an allocated physical page.
 *
 * alias:
 *     Return its writable, supervisor-only
 *     kernel virtual address.
 */
struct user_phys_ops {
    bool (*alloc)(uint64_t *physical);

    void (*release)(uint64_t physical);

    void *(*alias)(uint64_t physical);
};

bool user_space_init(
    const struct user_phys_ops *physical,
    struct user_backend *backend
);

#endif
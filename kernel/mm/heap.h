#ifndef NULLOS_HEAP_H
#define NULLOS_HEAP_H

#include <stdbool.h>
#include <stddef.h>

#define HEAP_CAPACITY (64u * 1024u)
#define HEAP_ALIGNMENT 16u

struct heap_stats {
    size_t capacity;
    size_t used;
    size_t available;
    size_t largest_free;
    size_t allocations;
    size_t free_runs;
    size_t metadata_bytes;
};

void *kmalloc(size_t size);

void *kcalloc(
    size_t count,
    size_t size
);

void *krealloc(
    void *ptr,
    size_t size
);

bool kfree(void *ptr);

bool heap_get_stats(
    struct heap_stats *out
);

bool heap_self_test(void);

#endif
#ifndef NULLOS_PAGEHEAP_H
#define NULLOS_PAGEHEAP_H

#include <stdbool.h>
#include <stddef.h>

struct pageheap_stats {
    size_t capacity;
    size_t committed;
    size_t available;
    size_t largest_free;
    size_t allocations;
};

void *kvmalloc(size_t size);

bool kvfree(void *ptr);

bool pageheap_get_stats(
    struct pageheap_stats *out
);

bool pageheap_self_test(void);

#endif
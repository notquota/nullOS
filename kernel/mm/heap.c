#include "heap.h"
#include <stdint.h>

#define SLOT_COUNT \
    (HEAP_CAPACITY / HEAP_ALIGNMENT)

#define CONTINUATION UINT16_MAX

/*
 * Keep both arrays inside the loaded kernel image.
 * Our current linker does not support uninitialized BSS.
 */

static _Alignas(HEAP_ALIGNMENT)
unsigned char arena[HEAP_CAPACITY]
    __attribute__((section(".data"))) = {0};

static uint16_t slots[SLOT_COUNT]
    __attribute__((section(".data"))) = {0};

_Static_assert(
    HEAP_CAPACITY % HEAP_ALIGNMENT == 0,
    "Heap alignment"
);

_Static_assert(
    SLOT_COUNT < CONTINUATION,
    "Slot count overflow"
);

static size_t blocks_for(size_t size)
{
    return size / HEAP_ALIGNMENT +
           (size % HEAP_ALIGNMENT != 0);
}

static void mark(
    size_t first,
    size_t count
)
{
    slots[first] = (uint16_t)count;

    for (size_t i = 1; i < count; ++i)
        slots[first + i] = CONTINUATION;
}

static bool locate(
    const void *ptr,
    size_t *first,
    size_t *count
)
{
    uintptr_t address = (uintptr_t)ptr;
    uintptr_t base = (uintptr_t)arena;

    if (
        address < base ||
        address - base >= HEAP_CAPACITY
    ) {
        return false;
    }

    size_t offset = (size_t)(address - base);

    if (offset % HEAP_ALIGNMENT)
        return false;

    size_t index = offset / HEAP_ALIGNMENT;
    size_t length = slots[index];

    if (
        !length ||
        length == CONTINUATION ||
        length > SLOT_COUNT - index
    ) {
        return false;
    }

    for (size_t i = 1; i < length; ++i) {
        if (slots[index + i] != CONTINUATION)
            return false;
    }

    *first = index;
    *count = length;

    return true;
}

void *kmalloc(size_t size)
{
    if (!size || size > HEAP_CAPACITY)
        return NULL;

    size_t needed = blocks_for(size);
    size_t run = 0;

    for (size_t i = 0; i < SLOT_COUNT; ++i) {
        run = slots[i] ? 0 : run + 1;

        if (run == needed) {
            size_t first = i + 1 - run;

            mark(first, needed);

            return arena + first * HEAP_ALIGNMENT;
        }
    }

    return NULL;
}

bool kfree(void *ptr)
{
    if (!ptr)
        return true;

    size_t first;
    size_t count;

    if (!locate(ptr, &first, &count))
        return false;

    /*
     * Erase released data before making the
     * memory available to subsequent allocations.
     */

    volatile unsigned char *p = ptr;

    for (
        size_t i = 0;
        i < count * HEAP_ALIGNMENT;
        ++i
    ) {
        p[i] = 0;
    }

    for (size_t i = 0; i < count; ++i)
        slots[first + i] = 0;

    return true;
}

void *kcalloc(
    size_t count,
    size_t size
)
{
    if (
        !count ||
        !size ||
        count > SIZE_MAX / size
    ) {
        return NULL;
    }

    size_t total = count * size;

    unsigned char *ptr = kmalloc(total);

    if (!ptr)
        return NULL;

    for (size_t i = 0; i < total; ++i)
        ptr[i] = 0;

    return ptr;
}

void *krealloc(
    void *ptr,
    size_t size
)
{
    if (!ptr)
        return kmalloc(size);

    size_t first;
    size_t old_count;

    if (!locate(ptr, &first, &old_count))
        return NULL;

    if (!size) {
        kfree(ptr);
        return NULL;
    }

    if (size > HEAP_CAPACITY)
        return NULL;

    size_t needed = blocks_for(size);

    if (needed == old_count)
        return ptr;

    /*
     * Shrink an existing allocation.
     */

    if (needed < old_count) {
        volatile unsigned char *p = ptr;

        for (
            size_t i = needed * HEAP_ALIGNMENT;
            i < old_count * HEAP_ALIGNMENT;
            ++i
        ) {
            p[i] = 0;
        }

        for (
            size_t i = needed;
            i < old_count;
            ++i
        ) {
            slots[first + i] = 0;
        }

        mark(first, needed);

        return ptr;
    }

    /*
     * Attempt to expand the allocation in place.
     */

    bool fits = needed <= SLOT_COUNT - first;

    if (fits) {
        for (
            size_t i = old_count;
            i < needed;
            ++i
        ) {
            if (slots[first + i]) {
                fits = false;
                break;
            }
        }
    }

    if (fits) {
        mark(first, needed);
        return ptr;
    }

    /*
     * Allocate a larger region and preserve data.
     */

    unsigned char *replacement = kmalloc(size);

    if (!replacement)
        return NULL;

    const unsigned char *old = ptr;

    for (
        size_t i = 0;
        i < old_count * HEAP_ALIGNMENT;
        ++i
    ) {
        replacement[i] = old[i];
    }

    kfree(ptr);

    return replacement;
}

bool heap_get_stats(struct heap_stats *out)
{
    if (!out)
        return false;

    *out = (struct heap_stats){0};

    out->capacity = HEAP_CAPACITY;
    out->metadata_bytes = sizeof(slots);

    size_t run = 0;

    for (size_t i = 0; i < SLOT_COUNT; ++i) {
        if (!slots[i]) {
            out->available += HEAP_ALIGNMENT;

            if (!run)
                ++out->free_runs;

            run += HEAP_ALIGNMENT;

            if (run > out->largest_free)
                out->largest_free = run;

        } else {
            out->used += HEAP_ALIGNMENT;

            run = 0;

            if (slots[i] != CONTINUATION)
                ++out->allocations;
        }
    }

    return true;
}

bool heap_self_test(void)
{
    unsigned char *a = kmalloc(32);
    unsigned char *b = kcalloc(8, 4);

    bool ok = false;

    if (!a || !b)
        goto done;

    for (size_t i = 0; i < 32; ++i) {
        if (b[i] != 0)
            goto done;

        a[i] = (unsigned char)i;
    }

    unsigned char *next = krealloc(a, 128);

    if (!next)
        goto done;

    a = next;

    for (size_t i = 0; i < 32; ++i) {
        if (a[i] != (unsigned char)i)
            goto done;
    }

    next = krealloc(a, 16);

    if (!next)
        goto done;

    a = next;

    for (size_t i = 0; i < 16; ++i) {
        if (a[i] != (unsigned char)i)
            goto done;
    }

    ok = true;

done:

    if (!kfree(a))
        ok = false;

    if (!kfree(b))
        ok = false;

    return ok;
}
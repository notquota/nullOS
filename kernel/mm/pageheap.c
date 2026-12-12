#include "pageheap.h"
#include "paging.h"
#include "pmm.h"

#define CONT UINT16_MAX

#define CAPACITY \
    ((size_t)PAGING_HEAP_PAGES * PAGING_PAGE_SIZE)

static uint16_t runs[PAGING_HEAP_PAGES]
    __attribute__((section(".data"))) = {0};


/* Clear memory */

static void erase(void *ptr, size_t size)
{
    volatile unsigned char *p = ptr;

    for (size_t i = 0; i < size; ++i)
        p[i] = 0;
}


/* Release physical memory */

static bool release(
    unsigned first,
    unsigned count
)
{
    for (unsigned i = 0; i < count; ++i) {
        uint64_t physical;

        if (!paging_unmap(first + i, &physical) ||
            !pmm_free_page(physical))
            return false;
    }

    return true;
}


/* Allocate contiguous virtual memory */

void *kvmalloc(size_t size)
{
    if (!paging_ready() ||
        !size ||
        size > CAPACITY)
        return NULL;

    unsigned count = (unsigned)(
        size / PAGING_PAGE_SIZE +
        (size % PAGING_PAGE_SIZE != 0)
    );

    unsigned run = 0;

    for (unsigned i = 0; i < PAGING_HEAP_PAGES; ++i) {

        run = runs[i] ? 0 : run + 1;

        if (run != count)
            continue;

        unsigned first = i + 1 - count;
        unsigned mapped = 0;

        while (mapped < count) {
            uint64_t frame;

            if (!pmm_alloc_page(&frame))
                break;

            if (!paging_map(first + mapped, frame)) {
                pmm_free_page(frame);
                break;
            }

            erase(
                paging_address(first + mapped),
                PAGING_PAGE_SIZE
            );

            ++mapped;
        }

        /* Roll back incomplete allocations. */

        if (mapped != count) {
            release(first, mapped);

            return NULL;
        }

        runs[first] = (uint16_t)count;

        for (unsigned j = 1; j < count; ++j)
            runs[first + j] = CONT;

        return paging_address(first);
    }

    return NULL;
}


/* Free virtual memory */

bool kvfree(void *ptr)
{
    if (!ptr)
        return true;

    if (!paging_ready())
        return false;

    uintptr_t address = (uintptr_t)ptr;
    uintptr_t base = (uintptr_t)paging_address(0);

    if (address < base ||
        address - base >= CAPACITY ||
        ((address - base) % PAGING_PAGE_SIZE))
        return false;

    unsigned first = (unsigned)(
        (address - base) / PAGING_PAGE_SIZE
    );

    unsigned count = runs[first];

    if (!count ||
        count == CONT ||
        count > PAGING_HEAP_PAGES - first)
        return false;

    for (unsigned i = 1; i < count; ++i) {
        if (runs[first + i] != CONT)
            return false;
    }

    erase(
        ptr,
        (size_t)count * PAGING_PAGE_SIZE
    );

    if (!release(first, count))
        return false;

    for (unsigned i = 0; i < count; ++i)
        runs[first + i] = 0;

    return true;
}


/* Page heap information */

bool pageheap_get_stats(
    struct pageheap_stats *out
)
{
    if (!out || !paging_ready())
        return false;

    *out = (struct pageheap_stats){0};

    out->capacity = CAPACITY;

    size_t run = 0;

    for (unsigned i = 0; i < PAGING_HEAP_PAGES; ++i) {

        if (runs[i]) {
            out->committed += PAGING_PAGE_SIZE;

            if (runs[i] != CONT)
                ++out->allocations;

            run = 0;

        } else {
            out->available += PAGING_PAGE_SIZE;

            run += PAGING_PAGE_SIZE;

            if (run > out->largest_free)
                out->largest_free = run;
        }
    }

    return true;
}


/* Internal memory self-test */

bool pageheap_self_test(void)
{
    struct pageheap_stats before;
    struct pageheap_stats after;

    struct pmm_stats old_pmm;
    struct pmm_stats new_pmm;

    if (!pageheap_get_stats(&before) ||
        !pmm_get_stats(&old_pmm))
        return false;

    volatile unsigned char *p = kvmalloc(8193);

    if (!p)
        return false;

    bool ok = true;

    for (size_t i = 0; i < 8193; ++i) {
        if (p[i] != 0)
            ok = false;

        p[i] = (unsigned char)(i ^ 0xa5u);
    }

    for (size_t i = 0; i < 8193; ++i) {
        if (p[i] != (unsigned char)(i ^ 0xa5u))
            ok = false;
    }

    if (!kvfree((void *)p))
        return false;

    return ok &&
        pageheap_get_stats(&after) &&
        pmm_get_stats(&new_pmm) &&
        before.committed == after.committed &&
        before.allocations == after.allocations &&
        old_pmm.free_pages == new_pmm.free_pages;
}
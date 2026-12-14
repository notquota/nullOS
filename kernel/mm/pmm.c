#include "pmm.h"

#define BITMAP_SIZE (PMM_PAGE_COUNT / 8u)

#define MIN_PROTECTED_END UINT64_C(0x100000)

#define DATA __attribute__((section(".data")))

static uint8_t managed[BITMAP_SIZE]
    DATA = {0};

static uint8_t allocated[BITMAP_SIZE]
    DATA = {0};

static struct pmm_stats stats DATA = {0};

static uint64_t hint DATA = 0;

static bool initialized DATA = false;

static bool bit_get(
    const uint8_t *map,
    uint64_t page
)
{
    return (
        map[page / 8] &
        (1u << (page % 8))
    ) != 0;
}

static void bit_set(
    uint8_t *map,
    uint64_t page,
    bool value
)
{
    uint8_t mask =
        (uint8_t)(1u << (page % 8));

    if (value)
        map[page / 8] |= mask;

    else
        map[page / 8] &= (uint8_t)~mask;
}

static uint64_t page_up(uint64_t address)
{
    return address / PMM_PAGE_SIZE +
           (address % PMM_PAGE_SIZE != 0);
}

static void apply_region(
    const volatile struct phys_region *r,
    bool usable_pass
)
{
    if (
        !(r->attributes & 1u) ||
        !r->length ||
        r->base >= PMM_ADDRESS_LIMIT
    ) {
        return;
    }

    bool usable =
        r->type == 1 &&
        !(r->attributes & 2u);

    if (usable != usable_pass)
        return;

    uint64_t end = r->base + r->length;

    if (end > PMM_ADDRESS_LIMIT)
        end = PMM_ADDRESS_LIMIT;

    /*
     * Usable regions must contain complete pages.
     *
     * Reserved regions exclude every page they
     * overlap, even partially.
     */

    uint64_t first = usable
        ? page_up(r->base)
        : r->base / PMM_PAGE_SIZE;

    uint64_t last = usable
        ? end / PMM_PAGE_SIZE
        : page_up(end);

    for (
        uint64_t page = first;
        page < last;
        ++page
    ) {
        bit_set(managed, page, usable);
    }
}

bool pmm_init(
    const volatile struct phys_map *map,
    uint64_t protected_end
)
{
    if (
        initialized ||
        protected_end < MIN_PROTECTED_END ||
        protected_end >= PMM_ADDRESS_LIMIT ||
        !physmap_valid(map)
    ) {
        return false;
    }

    /*
     * Reset allocator metadata.
     */

    for (uint64_t i = 0; i < BITMAP_SIZE; ++i) {
        managed[i] = 0;
        allocated[i] = 0;
    }

    /*
     * Pass 1: identify usable memory.
     */

    for (uint32_t i = 0; i < map->count; ++i) {
        apply_region(
            &map->regions[i],
            true
        );
    }

    /*
     * Pass 2: exclude reserved memory.
     */

    for (uint32_t i = 0; i < map->count; ++i) {
        apply_region(
            &map->regions[i],
            false
        );
    }

    /*
     * Protect occupied boot and kernel memory.
     *
     * protected_end must be supplied by the
     * kernel using its actual physical layout.
     */

    uint64_t protected_pages =
        page_up(protected_end);

    for (
        uint64_t i = 0;
        i < protected_pages;
        ++i
    ) {
        bit_set(managed, i, false);
    }

    /*
     * Calculate the available page count.
     */

    stats = (struct pmm_stats){0};

    stats.protected_end =
        protected_pages * PMM_PAGE_SIZE;

    for (
        uint64_t i = protected_pages;
        i < PMM_PAGE_COUNT;
        ++i
    ) {
        if (bit_get(managed, i))
            ++stats.managed_pages;
    }

    stats.free_pages = stats.managed_pages;

    hint = protected_pages;

    initialized = stats.managed_pages != 0;

    return initialized;
}

bool pmm_ready(void)
{
    return initialized;
}

bool pmm_alloc_page(uint64_t *address)
{
    if (!address)
        return false;

    *address = 0;

    if (!initialized || !stats.free_pages)
        return false;

    for (
        uint64_t i = 0;
        i < PMM_PAGE_COUNT;
        ++i
    ) {
        uint64_t page =
            (hint + i) % PMM_PAGE_COUNT;

        if (
            !bit_get(managed, page) ||
            bit_get(allocated, page)
        ) {
            continue;
        }

        bit_set(allocated, page, true);

        --stats.free_pages;
        ++stats.allocated_pages;

        hint = (page + 1) % PMM_PAGE_COUNT;

        *address = page * PMM_PAGE_SIZE;

        return true;
    }

    return false;
}

/* As with pmm_alloc_page, caller serializes PMM use. Only the low
 * identity-mapped, managed region is eligible. Free one page at a time. */
bool pmm_run11(unsigned count,uint64_t *address)
{
    if(!address || !initialized || !count || count>stats.free_pages) return false;
    unsigned run=0;
    for(uint64_t i=1;i<PMM_PAGE_COUNT;i++){
        if(!bit_get(managed,i) || bit_get(allocated,i)){run=0;continue;}
        if(++run!=count) continue;
        uint64_t first=i+1-count;
        for(uint64_t j=first;j<=i;j++) bit_set(allocated,j,true);
        stats.free_pages-=count;stats.allocated_pages+=count;
        *address=first*PMM_PAGE_SIZE;
        return true;
    }
    return false;
}

bool pmm_free_page(uint64_t address)
{
    if (
        !initialized ||
        address >= PMM_ADDRESS_LIMIT ||
        address % PMM_PAGE_SIZE
    ) {
        return false;
    }

    uint64_t page =
        address / PMM_PAGE_SIZE;

    /*
     * Reject reserved pages and pages that
     * are not currently allocated.
     */

    if (
        !bit_get(managed, page) ||
        !bit_get(allocated, page)
    ) {
        return false;
    }

    bit_set(allocated, page, false);

    ++stats.free_pages;
    --stats.allocated_pages;

    hint = page;

    return true;
}

bool pmm_get_stats(
    struct pmm_stats *out
)
{
    if (!out || !initialized)
        return false;

    *out = stats;

    return true;
}

bool pmm_self_test(void)
{
    struct pmm_stats before;
    struct pmm_stats after;

    if (
        !pmm_get_stats(&before) ||
        before.free_pages < 2
    ) {
        return false;
    }

    uint64_t a;
    uint64_t b;

    if (!pmm_alloc_page(&a))
        return false;

    if (!pmm_alloc_page(&b)) {
        pmm_free_page(a);
        return false;
    }

    bool ok =
        a != b &&
        a % PMM_PAGE_SIZE == 0 &&
        b % PMM_PAGE_SIZE == 0 &&
        a >= before.protected_end &&
        b >= before.protected_end &&
        pmm_get_stats(&after) &&
        after.free_pages == before.free_pages - 2 &&
        after.allocated_pages ==
            before.allocated_pages + 2;

    if (!pmm_free_page(a))
        ok = false;

    if (!pmm_free_page(b))
        ok = false;

    /*
     * Verify that an immediate double free
     * is rejected.
     */

    if (pmm_free_page(a))
        ok = false;

    if (!pmm_get_stats(&after))
        return false;

    return ok &&
        before.free_pages == after.free_pages &&
        before.allocated_pages ==
            after.allocated_pages;
}
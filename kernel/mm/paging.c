#include "paging.h"
#include "pmm.h"

#define PRESENT UINT64_C(1)
#define WRITE UINT64_C(2)
#define NX (UINT64_C(1) << 63)

#define EFER UINT32_C(0xc0000080)
#define EFER_NXE (UINT64_C(1) << 11)

#define ADDRESS_MASK UINT64_C(0x000ffffffffff000)

#define SLOT ((PAGING_HEAP_BASE >> 39) & 511u)

#define DATA __attribute__((section(".data")))

static _Alignas(4096)
uint64_t pdpt[512] DATA = {0};

static _Alignas(4096)
uint64_t pd[512] DATA = {0};

static _Alignas(4096)
volatile uint64_t pt[512] DATA = {0};

static bool ready DATA = false;

static uint64_t root_phys DATA = 0;


/* Enable CPU no-execute support */

static bool enable_nx(void)
{
    uint32_t a, b, c, d;

    __asm__ volatile(
        "cpuid"
        : "=a"(a), "=b"(b), "=c"(c), "=d"(d)
        : "0"(UINT32_C(0x80000000)), "2"(0u)
    );

    if (a < UINT32_C(0x80000001))
        return false;

    __asm__ volatile(
        "cpuid"
        : "=a"(a), "=b"(b), "=c"(c), "=d"(d)
        : "0"(UINT32_C(0x80000001)), "2"(0u)
    );

    if (!(d & (1u << 20)))
        return false;

    uint32_t lo, hi;

    __asm__ volatile(
        "rdmsr"
        : "=a"(lo), "=d"(hi)
        : "c"(EFER)
    );

    lo |= (uint32_t)EFER_NXE;

    __asm__ volatile(
        "wrmsr"
        :
        : "a"(lo), "d"(hi), "c"(EFER)
        : "memory"
    );

    return true;
}


/* CPU register access */

static uint64_t read_cr3(void)
{
    uint64_t value;

    __asm__ volatile(
        "mov %%cr3, %0"
        : "=r"(value)
    );

    return value;
}

static uint64_t read_cr4(void)
{
    uint64_t value;

    __asm__ volatile(
        "mov %%cr4, %0"
        : "=r"(value)
    );

    return value;
}


/* Invalidate cached address translations */

static void invalidate(uintptr_t address)
{
    __asm__ volatile(
        "invlpg (%0)"
        :
        : "r"(address)
        : "memory"
    );
}


/* Validate protected memory */

static bool protected_table(
    uint64_t address,
    uint64_t end
)
{
    return address != 0 &&
           !(address & (PAGING_PAGE_SIZE - 1)) &&
           address < end &&
           end - address >= PAGING_PAGE_SIZE;
}


/* Initialize protected heap paging */

bool paging_init(void)
{
    struct pmm_stats s;

    if (ready ||
        !pmm_get_stats(&s) ||
        (read_cr4() & (UINT64_C(1) << 12)))
        return false;

    uint64_t root = read_cr3() & ADDRESS_MASK;

    uint64_t a = (uintptr_t)pdpt;
    uint64_t b = (uintptr_t)pd;
    uint64_t c = (uintptr_t)pt;

    if (!protected_table(root, s.protected_end) ||
        !protected_table(a, s.protected_end) ||
        !protected_table(b, s.protected_end) ||
        !protected_table(c, s.protected_end) ||
        root == a ||
        root == b ||
        root == c)
        return false;

    volatile uint64_t *pml4 =
        (volatile uint64_t *)(uintptr_t)root;

    if (pml4[SLOT] != 0 || !enable_nx())
        return false;

    for (unsigned i = 0; i < 512; ++i) {
        pdpt[i] = 0;
        pd[i] = 0;
        pt[i] = 0;
    }

    pdpt[0] = b | PRESENT | WRITE;
    pd[0] = c | PRESENT | WRITE;

    __asm__ volatile("" ::: "memory");

    /* Entire heap region is non-executable. */

    pml4[SLOT] = a | PRESENT | WRITE | NX;

    __asm__ volatile("" ::: "memory");

    root_phys = root;
    ready = true;

    return true;
}


/* Paging status */

bool paging_ready(void)
{
    return ready &&
        (read_cr3() & ADDRESS_MASK) == root_phys;
}


/* Resolve a virtual heap page */

void *paging_address(unsigned index)
{
    if (index >= PAGING_HEAP_PAGES)
        return 0;

    return (void *)(uintptr_t)(
        PAGING_HEAP_BASE +
        (uint64_t)index * PAGING_PAGE_SIZE
    );
}


/* Map non-executable kernel data */

bool paging_map(
    unsigned index,
    uint64_t physical
)
{
    if (!paging_ready() ||
        index >= PAGING_HEAP_PAGES ||
        (physical & (PAGING_PAGE_SIZE - 1)) ||
        physical >= PMM_ADDRESS_LIMIT ||
        pt[index] != 0)
        return false;

    pt[index] =
        physical |
        PRESENT |
        WRITE |
        NX;

    invalidate(
        (uintptr_t)paging_address(index)
    );

    return true;
}


/* Unmap a kernel data page */

bool paging_unmap(
    unsigned index,
    uint64_t *physical
)
{
    if (!paging_ready() ||
        !physical ||
        index >= PAGING_HEAP_PAGES ||
        !(pt[index] & PRESENT))
        return false;

    *physical = pt[index] & ADDRESS_MASK;

    pt[index] = 0;

    invalidate(
        (uintptr_t)paging_address(index)
    );

    return true;
}

/* ======================================================
 * NullOS 7.6.3
 * TEMPORARY MMIO MAPPING WINDOW
 *
 * Single CPU.
 * Shell context only.
 * ====================================================== */

#define BAR_VA \
    (PAGING_HEAP_BASE + UINT64_C(0x200000))

_Static_assert(
    (PAGING_HEAP_BASE & 0x3FFFFFFF) == 0 &&
    PAGING_HEAP_PAGES <= 512 &&
    PAGING_PAGE_SIZE == 4096,
    "Check MMIO window placement"
);

static _Alignas(4096)
volatile uint64_t bar_pt[512]
    DATA = {0};


/* ======================================================
 * TEMPORARY DEVICE MAPPING
 * ====================================================== */

const char *bar_page_test(
    uint64_t physical,
    uint32_t *status
)
{
    if (!paging_ready())
        return "Kernel paging inactive.";

    /*
     * The current bootloader identity maps
     * the first GiB of physical memory.
     *
     * Reject that region to avoid conflicting
     * cache attributes.
     */

    if ((physical & 4095) ||
        physical < 0x40000000ull ||
        physical >= 0x100000000ull)
        return "Need aligned BAR0 in the 1-4 GiB window.";

    struct pmm_stats stats;

    uintptr_t table = (uintptr_t)bar_pt;

    if (!pmm_get_stats(&stats) ||
        !protected_table(
            table,
            stats.protected_end
        ))
        return "MMIO table not reserved.";


    /* ==================================================
     * CHECK PHYSICAL MEMORY MAP
     * ================================================== */

    const volatile struct phys_map *map =
        physmap_boot();

    if (!physmap_valid(map))
        return "No valid E820 map.";

    for (unsigned i = 0; i < map->count; i++) {

        const volatile struct phys_region *r =
            &map->regions[i];

        if ((r->attributes & 1) &&
            r->length &&
            r->type != 2 &&
            r->base < physical + 4096 &&
            physical < r->base + r->length)
            return "BAR overlaps RAM or another E820 region.";
    }


    /* ==================================================
     * CHECK EXISTING PAGE TABLES
     * ================================================== */

    volatile uint64_t *root =
        (volatile uint64_t *)(uintptr_t)root_phys;

    if (!(root[0] & PRESENT) ||
        (root[0] & ADDRESS_MASK) != 0x2000)
        return "Unexpected boot page tables.";

    volatile uint64_t *low =
        (volatile uint64_t *)(uintptr_t)0x2000;

    if (low[physical >> 30] & PRESENT)
        return "Possible identity alias.";

    if ((root[SLOT] & ADDRESS_MASK) !=
            (uintptr_t)pdpt ||
        (pdpt[0] & ADDRESS_MASK) !=
            (uintptr_t)pd ||
        (pdpt[0] & 128))
        return "Unexpected heap page tables.";

    for (unsigned i = 0; i < 512; i++) {

        if ((pt[i] & PRESENT) &&
            (pt[i] & ADDRESS_MASK) == physical)
            return "BAR already mapped in heap.";
    }


    /* ==================================================
     * VERIFY PAGE ATTRIBUTE TABLE
     * ================================================== */

    uint32_t a;
    uint32_t b;
    uint32_t c;
    uint32_t d;

    __asm__ volatile(
        "cpuid"
        : "=a"(a),
          "=b"(b),
          "=c"(c),
          "=d"(d)
        : "0"(1u),
          "2"(0u)
    );

    if (!(d & (1u << 16)))
        return "PAT unavailable.";

    /*
     * IA32_PAT
     */

    __asm__ volatile(
        "rdmsr"
        : "=a"(a),
          "=d"(d)
        : "c"(0x277u)
    );

    /*
     * PAT index 3 must represent uncached memory.
     */

    if (a >> 24)
        return "PAT entry 3 is not UC.";


    /* ==================================================
     * INSTALL TEMPORARY MMIO PAGE
     * ================================================== */

    volatile uint64_t *slot = &pd[1];

    if (*slot || bar_pt[0])
        return "MMIO window occupied.";

    /*
     * PRESENT
     * NX
     * PCD
     * PWT
     *
     * No user-access or writable flags.
     */

    bar_pt[0] =
        physical |
        PRESENT |
        NX |
        0x18u;

    *slot =
        table |
        PRESENT |
        NX;

    invalidate(BAR_VA);


    /* ==================================================
     * OPTIONAL E1000 STATUS READ
     *
     * Never read QCA9377 registers here.
     * ================================================== */

    if (status) {

        *status =
            *(volatile const uint32_t *)
            (uintptr_t)(BAR_VA + 8);
    }


    /* ==================================================
     * RELEASE MAPPING
     * ================================================== */

    *slot = 0;

    invalidate(BAR_VA);

    bar_pt[0] = 0;

    return 0;
}

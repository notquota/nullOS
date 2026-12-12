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
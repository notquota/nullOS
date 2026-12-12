#include "vmm.h"
#include "pmm.h"

#define ENTRIES 512u
#define PRESENT UINT64_C(1)
#define ADDRESS_MASK UINT64_C(0x000ffffffffff000)

#define DATA __attribute__((section(".data")))

static _Alignas(4096)
uint64_t tables[VMM_TABLE_COUNT][ENTRIES]
    DATA = {0};

struct table_meta {
    vmm_space_t owner;
    bool root;
};

static struct table_meta meta[VMM_TABLE_COUNT]
    DATA = {0};

static uint64_t pool_base DATA = 0;
static vmm_space_t next_id DATA = 1;
static bool initialized DATA = false;


/* Initialization */

uintptr_t vmm_pool_address(void)
{
    return (uintptr_t)tables;
}

bool vmm_init(uint64_t pool_physical)
{
    struct pmm_stats s;

    if (initialized ||
        !pmm_get_stats(&s) ||
        !pool_physical ||
        (pool_physical & (VMM_PAGE_SIZE - 1)) ||
        pool_physical > PMM_ADDRESS_LIMIT - sizeof(tables) ||
        pool_physical + sizeof(tables) > s.protected_end)
        return false;

    pool_base = pool_physical;
    initialized = true;

    return true;
}

bool vmm_ready(void)
{
    return initialized;
}


/* Internal address helpers */

static bool canonical(uint64_t address)
{
    uint64_t upper = address >> 48;

    return upper ==
        ((address & (UINT64_C(1) << 47))
            ? UINT64_C(0xffff)
            : 0);
}

static bool aligned(uint64_t address)
{
    return !(address & (VMM_PAGE_SIZE - 1));
}

static unsigned index_at(
    uint64_t address,
    unsigned level
)
{
    return (unsigned)(
        (address >> (12 + 9 * level)) & 511u
    );
}

static uint64_t table_physical(unsigned index)
{
    return pool_base + index * VMM_PAGE_SIZE;
}


/* Page-table management */

static int root_index(vmm_space_t space)
{
    if (!initialized || !space)
        return -1;

    for (unsigned i = 0; i < VMM_TABLE_COUNT; ++i) {
        if (meta[i].owner == space && meta[i].root)
            return (int)i;
    }

    return -1;
}

static int allocate_table(
    vmm_space_t owner,
    bool root
)
{
    for (unsigned i = 0; i < VMM_TABLE_COUNT; ++i) {
        if (meta[i].owner)
            continue;

        for (unsigned j = 0; j < ENTRIES; ++j)
            tables[i][j] = 0;

        meta[i].owner = owner;
        meta[i].root = root;

        return (int)i;
    }

    return -1;
}

static void release_table(unsigned index)
{
    for (unsigned i = 0; i < ENTRIES; ++i)
        tables[index][i] = 0;

    meta[index].owner = 0;
    meta[index].root = false;
}

static int child_index(
    vmm_space_t owner,
    uint64_t entry
)
{
    if (!(entry & PRESENT))
        return -1;

    uint64_t address = entry & ADDRESS_MASK;

    if (address < pool_base ||
        address - pool_base >= sizeof(tables))
        return -1;

    unsigned index = (unsigned)(
        (address - pool_base) / VMM_PAGE_SIZE
    );

    if (meta[index].owner != owner ||
        meta[index].root)
        return -1;

    return (int)index;
}


/* Address spaces */

bool vmm_create(vmm_space_t *space)
{
    if (!initialized || !space || !next_id)
        return false;

    if (allocate_table(next_id, true) < 0)
        return false;

    *space = next_id++;

    return true;
}

bool vmm_destroy(vmm_space_t space)
{
    if (root_index(space) < 0)
        return false;

    for (unsigned i = 0; i < VMM_TABLE_COUNT; ++i) {
        if (meta[i].owner == space)
            release_table(i);
    }

    return true;
}

bool vmm_root(
    vmm_space_t space,
    uint64_t *physical
)
{
    int root = root_index(space);

    if (root < 0 || !physical)
        return false;

    *physical = table_physical((unsigned)root);

    return true;
}


/* Virtual address mapping */

bool vmm_map(
    vmm_space_t space,
    uint64_t virtual_address,
    uint64_t physical,
    unsigned flags
)
{
    int current = root_index(space);

    if (current < 0 ||
        !canonical(virtual_address) ||
        !aligned(virtual_address) ||
        !aligned(physical) ||
        physical >= PMM_ADDRESS_LIMIT ||
        (flags & ~(VMM_WRITABLE | VMM_USER)))
        return false;

    uint64_t *parents[3];
    unsigned created[3];
    unsigned count = 0;

    for (int level = 3; level > 0; --level) {
        uint64_t *entry = &tables[current][
            index_at(virtual_address, (unsigned)level)
        ];

        if (*entry & PRESENT) {
            current = child_index(space, *entry);

            if (current < 0)
                goto rollback;

            continue;
        }

        int child = allocate_table(space, false);

        if (child < 0)
            goto rollback;

        parents[count] = entry;
        created[count++] = (unsigned)child;

        /*
         * Final write and user permissions
         * are determined by leaf entries.
         */

        *entry =
            table_physical((unsigned)child) |
            PRESENT |
            VMM_WRITABLE |
            VMM_USER;

        current = child;
    }

    uint64_t *leaf = &tables[current][
        index_at(virtual_address, 0)
    ];

    if (*leaf & PRESENT)
        goto rollback;

    *leaf = physical | PRESENT | flags;

    return true;

rollback:
    while (count) {
        --count;

        *parents[count] = 0;
        release_table(created[count]);
    }

    return false;
}


/* Page-table traversal */

static bool walk(
    vmm_space_t space,
    uint64_t address,
    unsigned path[4]
)
{
    int current = root_index(space);

    if (current < 0 || !canonical(address))
        return false;

    path[3] = (unsigned)current;

    for (int level = 3; level > 0; --level) {
        uint64_t entry = tables[current][
            index_at(address, (unsigned)level)
        ];

        current = child_index(space, entry);

        if (current < 0)
            return false;

        path[level - 1] = (unsigned)current;
    }

    return true;
}


/* Address translation */

bool vmm_translate(
    vmm_space_t space,
    uint64_t virtual_address,
    uint64_t *physical,
    unsigned *flags
)
{
    unsigned path[4];

    if (!physical ||
        !walk(space, virtual_address, path))
        return false;

    uint64_t leaf = tables[path[0]][
        index_at(virtual_address, 0)
    ];

    if (!(leaf & PRESENT))
        return false;

    *physical =
        (leaf & ADDRESS_MASK) |
        (virtual_address & (VMM_PAGE_SIZE - 1));

    if (flags) {
        *flags = (unsigned)(
            leaf & (VMM_WRITABLE | VMM_USER)
        );
    }

    return true;
}


/* Page unmapping and reclamation */

static bool table_empty(unsigned table)
{
    for (unsigned i = 0; i < ENTRIES; ++i) {
        if (tables[table][i] & PRESENT)
            return false;
    }

    return true;
}

bool vmm_unmap(
    vmm_space_t space,
    uint64_t virtual_address
)
{
    unsigned path[4];

    if (!aligned(virtual_address) ||
        !walk(space, virtual_address, path))
        return false;

    uint64_t *leaf = &tables[path[0]][
        index_at(virtual_address, 0)
    ];

    if (!(*leaf & PRESENT))
        return false;

    *leaf = 0;

    for (unsigned level = 0; level < 3; ++level) {
        if (!table_empty(path[level]))
            break;

        tables[path[level + 1]][
            index_at(virtual_address, level + 1)
        ] = 0;

        release_table(path[level]);
    }

    return true;
}


/* Memory statistics */

bool vmm_get_stats(struct vmm_stats *out)
{
    if (!initialized || !out)
        return false;

    *out = (struct vmm_stats){0};

    for (unsigned i = 0; i < VMM_TABLE_COUNT; ++i) {
        if (meta[i].owner) {
            ++out->used_tables;

            if (meta[i].root)
                ++out->spaces;
        }
    }

    out->free_tables =
        VMM_TABLE_COUNT - out->used_tables;

    return true;
}


/* Internal self-test */

bool vmm_self_test(void)
{
    struct vmm_stats before;
    struct vmm_stats after;

    vmm_space_t space = 0;

    uint64_t frame;
    uint64_t result;

    unsigned flags;

    if (!vmm_get_stats(&before) ||
        !pmm_alloc_page(&frame))
        return false;

    const uint64_t va =
        UINT64_C(0xffff800000001000);

    bool ok =
        vmm_create(&space) &&

        vmm_map(
            space,
            va,
            frame,
            VMM_WRITABLE
        ) &&

        !vmm_map(space, va, frame, 0) &&

        vmm_translate(
            space,
            va + 123,
            &result,
            &flags
        ) &&

        result == frame + 123 &&

        flags == VMM_WRITABLE &&

        vmm_unmap(space, va) &&

        !vmm_translate(
            space,
            va,
            &result,
            0
        );

    if (space && !vmm_destroy(space))
        ok = false;

    if (!pmm_free_page(frame))
        ok = false;

    return ok &&
        vmm_get_stats(&after) &&
        before.spaces == after.spaces &&
        before.used_tables == after.used_tables;
}
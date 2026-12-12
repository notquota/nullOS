#include "memory.h"

#include "../mm/heap.h"
#include "../mm/physmap.h"
#include "../mm/pmm.h"

static bool matches(
    const char *line,
    const char *name
)
{
    while (*line == ' ' || *line == '\t')
        ++line;

    while (*name) {
        if (*line++ != *name++)
            return false;
    }

    while (*line == ' ' || *line == '\t')
        ++line;

    return !*line;
}

static void number(
    struct vga_console *c,
    size_t value
)
{
    char digits[3 * sizeof(size_t)];
    unsigned n = 0;

    do {
        digits[n++] =
            (char)('0' + value % 10);

        value /= 10;

    } while (value);

    while (n)
        vga_putc(c, digits[--n]);
}

static void field(
    struct vga_console *c,
    const char *label,
    size_t value,
    const char *unit
)
{
    vga_write(c, label);
    number(c, value);
    vga_write(c, unit);
    vga_putc(c, '\n');
}

static void hex64(
    struct vga_console *c,
    uint64_t value
)
{
    static const char hex[] =
        "0123456789abcdef";

    vga_write(c, "0x");

    for (int shift = 60; shift >= 0; shift -= 4) {
        vga_putc(
            c,
            hex[(value >> shift) & 15u]
        );
    }
}

static void physical_info(
    struct vga_console *c
)
{
    struct phys_stats stats;

    if (!physmap_measure(
        physmap_boot(),
        &stats
    )) {
        vga_write(
            c,
            "BIOS memory map unavailable or invalid.\n"
        );

        return;
    }

    vga_write(c, "BIOS physical memory map\n");

    field(
        c,
        "Usable RAM:    ",
        stats.usable / 1024,
        " KiB"
    );

    field(
        c,
        "Reserved map:  ",
        stats.reserved / 1024,
        " KiB"
    );

    vga_write(c, "Address limit: ");

    hex64(c, stats.highest_address);

    vga_putc(c, '\n');

    vga_write(
        c,
        "Usable RAM is not yet free/allocatable RAM.\n"
    );
}

static void page_info(
    struct vga_console *c
)
{
    struct pmm_stats s;

    if (!pmm_get_stats(&s)) {
        vga_write(c, "PMM not initialized.\n");
        return;
    }

    vga_write(c, "Physical page allocator\n");

    field(
        c,
        "Page size:     ",
        PMM_PAGE_SIZE,
        " bytes"
    );

    field(
        c,
        "Managed pages: ",
        s.managed_pages,
        ""
    );

    field(
        c,
        "Free pages:    ",
        s.free_pages,
        ""
    );

    field(
        c,
        "Used pages:    ",
        s.allocated_pages,
        ""
    );

    field(
        c,
        "Managed RAM:   ",
        s.managed_pages * 4,
        " KiB"
    );

    field(
        c,
        "Free RAM:      ",
        s.free_pages * 4,
        " KiB"
    );

    field(
        c,
        "Allocated RAM: ",
        s.allocated_pages * 4,
        " KiB"
    );

    vga_write(c, "Protected below: ");

    hex64(c, s.protected_end);

    vga_putc(c, '\n');
}

static void show_map(
    struct vga_console *c
)
{
    const volatile struct phys_map *map =
        physmap_boot();

    if (!physmap_valid(map)) {
        vga_write(
            c,
            "BIOS memory map unavailable or invalid.\n"
        );

        return;
    }

    vga_write(
        c,
        "Base address        Length              BIOS type\n"
    );

    for (uint32_t i = 0; i < map->count; ++i) {
        const volatile struct phys_region *r =
            &map->regions[i];

        hex64(c, r->base);

        vga_write(c, "  ");

        hex64(c, r->length);

        vga_write(c, "  ");

        if (
            !(r->attributes & 1u) ||
            !r->length
        ) {
            vga_write(c, "Ignored");

        } else if (
            r->type == 1 &&
            (r->attributes & 2u)
        ) {
            vga_write(c, "Reserved by policy");

        } else {
            vga_write(
                c,
                physmap_type(r->type)
            );
        }

        vga_putc(c, '\n');
    }
}

bool memory_command(
    struct vga_console *c,
    const char *line
)
{
    if (matches(line, "meminfo pages")) {
        page_info(c);
        return true;
    }

    if (matches(line, "meminfo test")) {
        if (!pmm_ready()) {
            vga_write(
                c,
                "PMM not initialized.\n"
            );

        } else {
            vga_write(
                c,
                pmm_self_test()
                    ? "PMM self-test passed.\n"
                    : "PMM self-test failed or fewer than two free pages.\n"
            );
        }

        return true;
    }

    if (matches(line, "meminfo map")) {
        show_map(c);
        return true;
    }

    if (matches(line, "heaptest")) {
        vga_write(
            c,
            heap_self_test()
                ? "Heap self-test passed.\n"
                : "Heap self-test failed.\n"
        );

        return true;
    }

    bool brief = matches(line, "free");
    bool info = matches(line, "meminfo");
    bool detail = matches(line, "heapstat");

    if (!brief && !info && !detail)
        return false;

    struct heap_stats s;

    if (!heap_get_stats(&s)) {
        vga_write(
            c,
            "Heap statistics unavailable.\n"
        );

        return true;
    }

    vga_write(
        c,
        "Kernel heap (not total system RAM)\n"
    );

    field(
        c,
        "Capacity:      ",
        s.capacity,
        " bytes"
    );

    field(
        c,
        "Used:          ",
        s.used,
        " bytes"
    );

    field(
        c,
        "Available:     ",
        s.available,
        " bytes"
    );

    if (!brief) {
        field(
            c,
            "Metadata:      ",
            s.metadata_bytes,
            " bytes"
        );

        field(
            c,
            "Alignment:     ",
            HEAP_ALIGNMENT,
            " bytes"
        );

        field(
            c,
            "Largest free:  ",
            s.largest_free,
            " bytes"
        );

        field(
            c,
            "Allocations:   ",
            s.allocations,
            ""
        );

        field(
            c,
            "Free runs:     ",
            s.free_runs,
            ""
        );
    }

    if (info)
        physical_info(c);

    if (info || brief)
        page_info(c);

    return true;
}
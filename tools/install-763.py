from pathlib import Path
import re
import tempfile

mm = Path("kernel/mm/paging.c")
net = Path("kernel/drivers/net.c")
cli = Path("kernel/shell/net.inc")
helpfile = Path("kernel/shell/ast.inc")

s = cli.read_text()

m = re.search(
    r'^static void net_cmd\s*\([^)]*\)\s*\{',
    s,
    re.M
)

if not m or "ath9377_load" not in s:
    raise SystemExit(
        "Expected Chapter 7.6.2."
    )

for needle in (
    "protected_table(",
    "pd[512]",
    "pt[512]",
    "invalidate(",
    "paging_ready("
):
    if needle not in mm.read_text():
        raise SystemExit(
            "Different paging.c: " + needle
        )

if (
    any(
        "net_bar_test" in p.read_text()
        for p in (cli, net)
    )
    or "bar_pt" in mm.read_text()
):
    raise SystemExit(
        "Already installed or partially installed."
    )


# ============================================================
# MMIO PAGE TABLE
# ============================================================

paging = r"""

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
"""


# ============================================================
# PCI BAR DISCOVERY
# ============================================================

driver = r"""

/* ======================================================
 * PCI MMIO DIAGNOSTICS
 * ====================================================== */

extern const char *bar_page_test(
    uint64_t physical,
    uint32_t *status
);

struct bar_find {
    uint32_t id;
    uint32_t key;
};

static void bar_visit(
    Pci device,
    void *argument
)
{
    struct bar_find *find = argument;

    if (device.id == find->id &&
        !find->key)
        find->key = device.key;
}


/* ======================================================
 * NETWORK ADAPTER MMIO TEST
 * ====================================================== */

const char *net_bar_test(
    bool wifi,
    uint32_t *status
)
{
    struct bar_find find = {
        wifi
            ? 0x0042168cu
            : 0x100E8086u,
        0
    };

    pci_walk(bar_visit, &find);

    if (!find.key)
        return wifi
            ? "QCA9377 not visible on PCI."
            : "No Intel 82540EM.";

    /*
     * Confirm the device still exists.
     */

    if (cfg(find.key, 0) != find.id)
        return "PCI ID changed.";

    /*
     * Read BAR0.
     */

    uint32_t low =
        cfg(find.key, 0x10);

    if ((low & 1) ||
        ((low & 6) != 0 &&
         (low & 6) != 4))
        return "Unsupported BAR0 type.";

    uint64_t base = low & ~15u;

    /*
     * Process 64-bit memory BARs.
     */

    if ((low & 6) == 4) {

        base |=
            (uint64_t)cfg(
                find.key,
                0x14
            ) << 32;
    }

    if (!base)
        return "BAR0 unassigned.";

    /*
     * Ethernet register reads require
     * PCI memory decoding.
     */

    if (!wifi &&
        !(cfg(find.key, 4) & 2))
        return "PCI memory decoding disabled.";

    return bar_page_test(
        base,
        wifi ? 0 : status
    );
}
"""


# ============================================================
# AST MMIO COMMANDS
# ============================================================

cmd = r"""

    if ((equal(arg, "wifi") ||
         equal(arg, "net")) &&
        equal(rest, "mmio")) {

        if (uid) {

            print_line(
                c,
                "Root required."
            );

            return;
        }

        bool wifi = equal(arg, "wifi");

        uint32_t status = 0;

        const char *error =
            net_bar_test(
                wifi,
                &status
            );

        if (error) {

            print_line(c, error);

        } else if (wifi) {

            print_line(
                c,
                "QCA9377 BAR0 mapped and released."
            );

            print_line(
                c,
                "No wireless register read."
            );

        } else if (
            status == 0xFFFFFFFFu
        ) {

            print_line(
                c,
                "E1000 read returned all ones."
            );

        } else {

            vga_write(
                c,
                "E1000 STATUS = 0x"
            );

            net_hex(c, status, 8);

            print_line(
                c,
                (status & 2)
                    ? "  link up"
                    : "  link down"
            );
        }

        return;
    }
"""


# ============================================================
# PREPARE FILE UPDATES
# ============================================================

out = {
    mm:
        mm.read_text() + paging,

    net:
        net.read_text() + driver,

    cli:
        "extern const char *net_bar_test"
        "(bool,uint32_t *);\n"
        + s[:m.end()]
        + cmd
        + s[m.end():],

    helpfile:
        helpfile.read_text()
        .replace(
            "wifi [status|selftest|firmware]",
            "wifi [status|selftest|firmware|mmio]"
        )
        .replace(
            "net [status|up|down|renew|test|stats]",
            "net [status|up|down|renew|test|stats|mmio]"
        )
}


# ============================================================
# BACKUP
# ============================================================

backup = Path(
    tempfile.mkdtemp(
        prefix="build-backup-763-",
        dir="."
    )
)

for path in out:

    (backup / path.name).write_bytes(
        path.read_bytes()
    )


# ============================================================
# INSTALL
# ============================================================

for path, data in out.items():

    path.write_text(data)

    print("[ OK ] Updated", path)

print()
print("[ OK ] Installed temporary MMIO mapping.")
print("[ OK ] Installed PCI BAR diagnostics.")
print("[ OK ] Installed AST MMIO commands.")
print("[ OK ] NullOS Chapter 7.6.3")
print("[ OK ] Backup:", backup)
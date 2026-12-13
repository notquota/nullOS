from pathlib import Path
import re
import tempfile

D = Path("kernel/drivers")
S = Path("kernel/shell")

changes = {}


def patch(file, pattern, insert):
    text = file.read_text()

    matches = list(
        re.finditer(pattern, text, re.M)
    )

    if len(matches) != 1:
        raise SystemExit(
            f"Unexpected source: {file}. "
            "No changes made."
        )

    end = matches[0].end()

    changes[file] = (
        text[:end]
        + insert
        + text[end:]
    )


if "qca9377_read" in (D / "net.h").read_text():
    raise SystemExit("Already installed.")


# ============================================================
# QCA9377 HARDWARE INFORMATION
# ============================================================

patch(
    D / "net.h",
    r"const char \*wifi_name\s*\([^;]+;",
    """
typedef struct {
    uint32_t subsystem;

    uint8_t revision;

    uint64_t bar0;
} QcaInfo;

bool qca9377_read(
    Pci device,
    QcaInfo *info
);
"""
)


# ============================================================
# DEVICE IDENTIFICATION
# ============================================================

patch(
    D / "net.c",
    r"const char \*wifi_name\s*\(Pci\s+\w+\)"
    r"\s*\{\s*switch\s*\(\w+\.id\)\s*\{",
    """
    case 0x0042168cu:
        return "Qualcomm QCA9377 (ath10k)";
"""
)


# ============================================================
# QCA9377 PCI PROBE
# ============================================================

changes[D / "net.c"] += r"""

/* ======================================================
 * QUALCOMM ATHEROS QCA9377
 * PCI vendor: 168C
 * PCI device: 0042
 *
 * Read-only hardware discovery.
 * ====================================================== */

bool qca9377_read(
    Pci device,
    QcaInfo *info
)
{
    if (!info ||
        device.id != 0x0042168cu ||
        cfg(device.key, 0) != device.id)
        return false;

    /*
     * Read PCI revision.
     */

    info->revision =
        (uint8_t)cfg(device.key, 8);

    /*
     * Read subsystem vendor and device.
     */

    info->subsystem =
        cfg(device.key, 0x2C);

    /*
     * Read physical BAR0 address.
     *
     * Do not dereference it until the MMIO
     * mapping implementation is installed.
     */

    info->bar0 = 0;

    uint32_t low =
        cfg(device.key, 0x10);

    if (!(low & 1) &&
        ((low & 6) == 0 ||
         (low & 6) == 4)) {

        info->bar0 = low & ~15u;

        if ((low & 6) == 4) {

            info->bar0 |=
                (uint64_t)cfg(
                    device.key,
                    0x14
                ) << 32;
        }
    }

    return true;
}
"""


# ============================================================
# AST WIRELESS COMMANDS
# ============================================================

patch(
    S / "net.inc",
    r"^static void net_cmd\s*\([^)]*\)\s*\{",
    r"""
    if (equal(arg, "wifi") &&
        equal(rest, "selftest")) {

        Pci test = {
            .id = 0x0042168cu,
            .kind = 0x0280
        };

        const char *name = wifi_name(test);

        print_line(
            c,
            name ? name : "No match."
        );

        print_line(
            c,
            name
                ? "PASS: simulated PCI ID only."
                : "FAIL: PCI ID lookup."
        );

        return;
    }

    if (equal(arg, "wifi") &&
        equal(rest, "status")) {

        struct qca_scan scan = {
            c,
            0
        };

        pci_walk(qca_visit, &scan);

        if (!scan.count)
            print_line(
                c,
                "QCA9377 not visible on this PCI bus."
            );

        return;
    }
"""
)


# ============================================================
# WIRELESS STATUS DISPLAY
# ============================================================

helpers = r"""

struct qca_scan {
    struct vga_console *c;

    unsigned count;
};

static void qca_visit(
    Pci device,
    void *ctx
)
{
    struct qca_scan *scan = ctx;

    struct vga_console *c = scan->c;

    QcaInfo info;

    if (!qca9377_read(device, &info))
        return;

    scan->count++;

    print_line(
        c,
        "Qualcomm Atheros QCA9377  168c:0042"
    );

    vga_write(c, "Subsystem: ");

    net_hex(c, info.subsystem, 4);

    vga_putc(c, ':');

    net_hex(
        c,
        info.subsystem >> 16,
        4
    );

    vga_write(c, "  Revision: ");

    net_hex(c, info.revision, 2);

    vga_putc(c, '\n');

    if (info.subsystem == 0x08A611ADu &&
        info.revision == 0x31) {

        print_line(
            c,
            "Matches the laptop's reported adapter."
        );
    }

    print_line(
        c,
        info.bar0
            ? "BAR0: memory assigned"
            : "BAR0: unavailable"
    );

    print_line(
        c,
        "PCI detected. Radio not initialized."
    );
}
"""

file = S / "net.inc"

changes[file] = changes[file].replace(
    "static void net_cmd(",
    helpers + "\nstatic void net_cmd(",
    1
)

if "static void qca_visit(" not in changes[file]:
    raise SystemExit(
        "Unexpected net.inc. No changes made."
    )


# ============================================================
# UPDATE AST HELP
# ============================================================

file = S / "ast.inc"

changes[file] = re.sub(
    r'(\{"wifi",\s*)"wifi"',
    r'\1"wifi [status|selftest]"',
    file.read_text()
)


# ============================================================
# BACKUP AND INSTALL
# ============================================================

backup = Path(
    tempfile.mkdtemp(
        prefix="build-backup-qca-",
        dir="."
    )
)

for path in changes:

    destination = backup / path

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    destination.write_bytes(
        path.read_bytes()
    )

for path, text in changes.items():

    path.write_text(text)

    print("[ OK ] Updated", path)

print()
print("[ OK ] Installed QCA9377 PCI probe.")
print("[ OK ] Installed wireless self-test.")
print("[ OK ] Backup:", backup)
from pathlib import Path
import re
import tempfile

d = Path("kernel/drivers/wifi/ath10k")
p = Path("kernel/shell/net.inc")
h = Path("kernel/shell/ast.inc")

s = p.read_text()

m = re.search(
    r'^static void net_cmd\s*\([^)]*\)\s*\{',
    s,
    re.M
)

if (
    not m
    or "net_bar_test" not in s
    or "ath9377_load" not in s
):
    raise SystemExit(
        "Expected Chapter 7.6.3. Nothing changed."
    )

if (
    (d / "ce.c").exists()
    or (d / "ce.h").exists()
    or "ce_test" in s
):
    raise SystemExit(
        "CE files or command already present."
    )


# ============================================================
# COPY ENGINE HEADER
# ============================================================

hdr = r"""#pragma once

#include "firmware.h"

/* Copy Engine statistics. */

typedef struct {
    size_t bytes;

    size_t descriptors;

    size_t wraps;

} CeStats;


/* Copy Engine software self-test. */

const char *ce_test(
    CeStats *stats
);
"""


# ============================================================
# COPY ENGINE IMPLEMENTATION
# ============================================================

src = r"""#include "ce.h"
#include "../../../mm/pmm.h"

/* ======================================================
 * NULL OS ATH10K COPY ENGINE
 * ====================================================== */

enum {
    N = 16,
    BLOCK = 256
};


/* ======================================================
 * HARDWARE DESCRIPTOR FORMAT
 * ====================================================== */

typedef struct {
    uint32_t addr;

    uint16_t len;

    uint16_t flags;

} Desc;

_Static_assert(
    sizeof(Desc) == 8 &&
    offsetof(Desc, flags) == 6,
    "Invalid CE descriptor layout"
);


/* ======================================================
 * RESERVED TRANSFER MEMORY
 *
 * 4096-byte aligned.
 * Explicitly initialized .data storage.
 * ====================================================== */

static _Alignas(4096) struct {
    uint8_t data[N][BLOCK];

    volatile Desc ring[N];

} pool __attribute__((
    section(".data")
)) = {0};


/* ======================================================
 * CIRCULAR QUEUE
 * ====================================================== */

static unsigned advance(unsigned index)
{
    return (index + 1) % N;
}


/* ======================================================
 * SUBMIT TRANSFER DESCRIPTOR
 * ====================================================== */

static bool put(
    unsigned *tail,
    unsigned head,
    const uint8_t *source,
    size_t length
)
{
    unsigned index = *tail;

    /*
     * Reject invalid transfers.
     */

    if (!source ||
        !length ||
        length > BLOCK)
        return false;

    /*
     * Leave one entry empty to distinguish a
     * full queue from an empty queue.
     */

    if (advance(index) == head)
        return false;

    /*
     * Stage payload in reserved memory.
     */

    for (size_t j = 0; j < length; j++)
        pool.data[index][j] = source[j];

    /*
     * Prepare descriptor.
     *
     * The current kernel uses identity-mapped
     * low memory for these static buffers.
     */

    pool.ring[index].addr =
        (uint32_t)(uintptr_t)pool.data[index];

    pool.ring[index].len =
        (uint16_t)length;

    pool.ring[index].flags = 0;

    *tail = advance(index);

    return true;
}


/* ======================================================
 * COPY ENGINE SELF-TEST
 * ====================================================== */

const char *ce_test(CeStats *stats)
{
    if (!stats)
        return "Missing counters.";

    *stats = (CeStats){0};


    /* ==================================================
     * LOAD EMBEDDED FIRMWARE
     * ================================================== */

    AthBundle bundle;

    const char *error =
        ath9377_load(&bundle);

    if (error)
        return error;

    if (!bundle.image.n ||
        !bundle.otp.n ||
        !bundle.board.n)
        return "Missing image, OTP or matching board.";


    /* ==================================================
     * VERIFY MEMORY RESERVATION
     * ================================================== */

    struct pmm_stats memory;

    uintptr_t base = (uintptr_t)&pool;

    if (!pmm_get_stats(&memory))
        return "Physical memory manager unavailable.";

    if (base + sizeof pool > memory.protected_end)
        return "CE pool outside protected memory.";

    if (base + sizeof pool > 0x40000000ull)
        return "CE pool outside identity memory.";

    if (base & 4095)
        return "CE pool alignment failed.";

    if ((uintptr_t)pool.ring & 7)
        return "Descriptor ring alignment failed.";


    /* ==================================================
     * INITIALIZE QUEUE
     * ================================================== */

    unsigned head = 0;

    unsigned tail = 0;

    AthBlob blobs[] = {
        bundle.image,
        bundle.otp,
        bundle.board
    };


    /* ==================================================
     * INVALID LENGTH TEST
     * ================================================== */

    if (put(
        &tail,
        head,
        bundle.image.p,
        0
    )) {

        return "Zero-length descriptor accepted.";
    }

    if (put(
        &tail,
        head,
        bundle.image.p,
        BLOCK + 1
    )) {

        return "Oversized descriptor accepted.";
    }


    /* ==================================================
     * TRANSFER LOOP
     * ================================================== */

    for (unsigned b = 0; b < 3; b++) {

        AthBlob source = blobs[b];

        size_t sent = 0;

        size_t done = 0;

        while (done < source.n) {

            /*
             * Fill available queue entries.
             */

            while (
                sent < source.n &&
                advance(tail) != head
            ) {

                size_t length =
                    source.n - sent;

                if (length > BLOCK)
                    length = BLOCK;

                if (!put(
                    &tail,
                    head,
                    source.p + sent,
                    length
                )) {

                    return "Enqueue failed.";
                }

                if (!tail)
                    stats->wraps++;

                sent += length;
            }


            /*
             * Verify queue overflow protection.
             */

            if (advance(tail) == head &&
                put(
                    &tail,
                    head,
                    source.p,
                    1
                )) {

                return "Full ring accepted a descriptor.";
            }

            if (head == tail)
                return "Ring stalled.";


            /* ==========================================
             * SOFTWARE DEVICE SIMULATION
             *
             * The CPU consumes each descriptor instead
             * of issuing a physical device transfer.
             * ========================================== */

            Desc descriptor =
                pool.ring[head];

            size_t expected =
                source.n - done;

            if (expected > BLOCK)
                expected = BLOCK;


            /*
             * Verify descriptor contents.
             */

            if (descriptor.addr !=
                (uintptr_t)pool.data[head])
                return "Descriptor address mismatch.";

            if (descriptor.len != expected)
                return "Descriptor length mismatch.";

            if (descriptor.flags)
                return "Unexpected descriptor flags.";


            /*
             * Verify every transferred byte.
             */

            const volatile uint8_t *data =
                (const volatile uint8_t *)
                (uintptr_t)descriptor.addr;

            for (
                size_t j = 0;
                j < expected;
                j++
            ) {

                if (data[j] != source.p[done + j])
                    return "Payload mismatch.";
            }


            /*
             * Complete the descriptor.
             */

            done += expected;

            stats->bytes += expected;

            stats->descriptors++;

            head = advance(head);
        }

        if (head != tail)
            return "Ring did not drain.";
    }

    return 0;
}
"""


# ============================================================
# AST WIFI DMA COMMAND
# ============================================================

cmd = r"""

    if (equal(arg, "wifi") &&
        equal(rest, "dma")) {

        if (uid) {

            print_line(
                c,
                "Root required."
            );

            return;
        }

        CeStats stats;

        const char *error =
            ce_test(&stats);

        if (error) {

            print_line(c, error);

            return;
        }

        print_line(
            c,
            "CE0 software ring: PASS"
        );

        metric(
            c,
            "Verified bytes: ",
            stats.bytes
        );

        metric(
            c,
            "Descriptors:    ",
            stats.descriptors
        );

        metric(
            c,
            "Ring wraps:     ",
            stats.wraps
        );

        print_line(
            c,
            "CPU test only. No device DMA."
        );

        return;
    }
"""


# ============================================================
# BACKUP
# ============================================================

backup = Path(
    tempfile.mkdtemp(
        prefix="build-backup-764-",
        dir="."
    )
)

for file in (p, h):

    (backup / file.name).write_bytes(
        file.read_bytes()
    )


# ============================================================
# INSTALL
# ============================================================

(d / "ce.h").write_text(hdr)

(d / "ce.c").write_text(src)

p.write_text(
    '#include "../drivers/wifi/ath10k/ce.h"\n'
    + s[:m.end()]
    + cmd
    + s[m.end():]
)

h.write_text(
    h.read_text().replace(
        "wifi [status|selftest|firmware|mmio]",
        "wifi [status|selftest|firmware|mmio|dma]"
    )
)

print("[ OK ] Installed Copy Engine header.")
print("[ OK ] Installed descriptor queue.")
print("[ OK ] Installed transfer buffers.")
print("[ OK ] Installed firmware verification.")
print("[ OK ] Installed AST DMA test.")
print()
print("[ OK ] NullOS Chapter 7.6.4")
print("[ OK ] Backup:", backup)
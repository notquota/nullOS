#include "../kernel/security/slot11.h"

static void line11(unsigned row, const char *s)
{
    volatile uint16_t *p =
        (volatile uint16_t *)0xb8000 + 80 * row;

    while (*s)
        *p++ = 0x0700 | (uint8_t)*s++;
}

void boot_main(uint32_t limit, unsigned key)
{
    uint8_t *a = (uint8_t *)0x200000;
    uint8_t *b = a + SPAN11 * 512;

    unsigned n = 0;

    line11(2, "Verifying signed kernel slots...");

    int slot = choose11(a, b, key, &n);

    if (slot < 0) {
        line11(3, "No valid kernel. Use recovery media.");
        return;
    }

    const uint8_t *h = slot ? b : a;

    uint64_t tag =
        ((uint64_t)(MAGIC11 + slot) << 32)
        | be713(h + 20);

    /*
     * The envelope has already been verified.
     * Copy only the raw kernel, skipping its 16-byte envelope.
     */
    const uint8_t *src =
        h + HEADER11 + KERNEL_HEADER11;

    line11(
        3,
        slot ? "Starting NullOS from B" : "Starting NullOS from A"
    );

    /*
     * Destination is below the source, including slot A.
     */
    for (unsigned i = 0; i < n; i++)
        ((volatile uint8_t *)a)[i] = src[i];

    void (*entry)(
        uint64_t,
        uint64_t,
        uint64_t,
        uint64_t
    ) = (void *)(uintptr_t)a;

    entry(
        (0x200000ull + n + 4095) & ~4095ull,
        limit,
        tag,
        DISK_ID11
    );
}
#include <stdint.h>

#define KERNEL_ADDRESS 0x200000ULL
#define PAGE_SIZE 4096ULL

static void line(unsigned row, const char *text)
{
    volatile uint16_t *vga =
        (volatile uint16_t *)0xb8000 + row * 80;

    while (*text) {
        *vga++ = 0x0700u | (uint8_t)*text++;
    }
}

void boot_main(
    uint32_t length,
    uint32_t checksum,
    uint32_t memory_limit
)
{
    const uint8_t *kernel =
        (const void *)KERNEL_ADDRESS;

    line(0, "NullOS 64-bit LBA bootloader");

    if (!length) {
        line(1, "No kernel installed.");
        return;
    }

    uint32_t sum = 0;

    for (uint32_t i = 0; i < length; ++i) {
        sum += kernel[i];
    }

    if (sum != checksum) {
        line(1, "Kernel checksum failed.");
        return;
    }

    uint64_t first_free =
        (KERNEL_ADDRESS + length + PAGE_SIZE - 1)
        & ~(PAGE_SIZE - 1);

    line(1, "Starting kernel...");

    void (*kernel_entry)(uint64_t, uint64_t, uint64_t, uint64_t) =
        (void (*)(uint64_t, uint64_t, uint64_t, uint64_t))(uintptr_t)kernel;

    kernel_entry(first_free, memory_limit, 0, 0);

    line(2, "Kernel returned.");
}
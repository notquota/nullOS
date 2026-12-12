#include "user_mode.h"
#include <stddef.h>

#define DATA __attribute__((section(".data")))
#define GDT_MAX 256u

struct __attribute__((packed)) gdtr {
    uint16_t limit;
    uint64_t base;
};

struct __attribute__((packed)) tss64 {
    uint32_t reserved0;

    uint64_t rsp0;
    uint64_t rsp1;
    uint64_t rsp2;

    uint64_t reserved1;

    uint64_t ist[7];

    uint64_t reserved2;

    uint16_t reserved3;
    uint16_t iomap;
};

_Static_assert(sizeof(struct gdtr) == 10, "GDTR");
_Static_assert(sizeof(struct tss64) == 104, "TSS");

_Static_assert(
    offsetof(struct tss64, rsp0) == 4,
    "RSP0"
);

_Static_assert(
    offsetof(struct tss64, iomap) == 102,
    "I/O map"
);

static uint64_t gdt[GDT_MAX]
    DATA __attribute__((aligned(16))) = {0};

static struct tss64 tss DATA = {0};

static uint16_t user_cs DATA = 0;
static uint16_t user_ss DATA = 0;

static bool installed DATA = false;

static bool valid_stack(uintptr_t top)
{
    return top != 0 &&
           (top & 15) == 0;
}

bool user_mode_ready(void)
{
    return installed;
}

bool user_mode_init(uintptr_t kernel_stack_top)
{
    if (installed || !valid_stack(kernel_stack_top))
        return false;

    struct gdtr old;

    uint16_t tr;
    uint16_t cs;

    __asm__ volatile(
        "sgdt %0"
        : "=m"(old)
    );

    __asm__ volatile(
        "str %0"
        : "=r"(tr)
    );

    __asm__ volatile(
        "mov %%cs, %0"
        : "=r"(cs)
    );

    size_t bytes = (size_t)old.limit + 1;

    /*
     * Preserve existing kernel descriptors.
     * Do not replace an existing loaded TSS.
     */
    if (tr != 0 ||
        (cs & 7) != 0 ||
        cs == 0 ||
        (size_t)cs + 8 > bytes ||
        old.base == 0 ||
        bytes % 8 ||
        bytes > (GDT_MAX - 4) * 8) {

        return false;
    }

    size_t n = bytes / 8;

    const volatile unsigned char *source =
        (const volatile unsigned char *)
        (uintptr_t)old.base;

    unsigned char *destination =
        (unsigned char *)gdt;

    for (size_t i = 0; i < bytes; i++)
        destination[i] = source[i];

    /*
     * Ring 3 code and data descriptors.
     */
    gdt[n] =
        UINT64_C(0x00affa000000ffff);

    gdt[n + 1] =
        UINT64_C(0x00cff2000000ffff);

    user_cs = (uint16_t)(n * 8) | 3;

    user_ss = (uint16_t)((n + 1) * 8) | 3;

    /*
     * Ring 0 stack for privilege transitions.
     */
    tss.rsp0 = kernel_stack_top;

    /*
     * No userspace I/O permission bitmap.
     */
    tss.iomap = sizeof(tss);

    uint64_t base = (uintptr_t)&tss;

    uint64_t limit = sizeof(tss) - 1;

    /*
     * Construct the 16-byte TSS descriptor.
     */
    gdt[n + 2] =
        (limit & 0xffff) |
        ((base & 0xffffff) << 16) |
        (UINT64_C(0x89) << 40) |
        (((limit >> 16) & 0xf) << 48) |
        (((base >> 24) & 0xff) << 56);

    gdt[n + 3] = base >> 32;

    uint16_t selector =
        (uint16_t)((n + 2) * 8);

    struct gdtr next = {
        (uint16_t)((n + 4) * 8 - 1),
        (uintptr_t)gdt
    };

    /*
     * Caller must be on the sole CPU,
     * with interrupts disabled.
     */
    __asm__ volatile(
        "lgdt %0"
        :
        : "m"(next)
        : "memory"
    );

    __asm__ volatile(
        "ltr %0"
        :
        : "r"(selector)
        : "memory"
    );

    installed = true;

    return true;
}

bool user_mode_set_kernel_stack(uintptr_t top)
{
    if (!installed || !valid_stack(top))
        return false;

    tss.rsp0 = top;

    return true;
}

bool user_mode_build_frame(
    uintptr_t rip,
    uintptr_t rsp,
    struct user_mode_frame *out
)
{
    if (!installed || !out ||
        rip < 4096 ||
        rsp < 4096 ||
        rip >= UINT64_C(0x0000800000000000) ||
        rsp >= UINT64_C(0x0000800000000000) ||
        (rsp & 15)) {

        return false;
    }

    *out = (struct user_mode_frame){
        rip,
        user_cs,
        0x202,
        rsp,
        user_ss
    };

    return true;
}
#include "user_runtime.h"
#include "user_mode.h"

#define DATA __attribute__((section(".data")))

#define IDT_ENTRIES 256u

#define SYSCALL_VECTOR 0x80u

struct __attribute__((packed)) idtr {
    uint16_t limit;
    uint64_t base;
};

struct __attribute__((packed)) gate {
    uint16_t low;
    uint16_t selector;

    uint8_t ist;
    uint8_t attr;

    uint16_t mid;
    uint32_t high;

    uint32_t zero;
};

_Static_assert(
    sizeof(struct gate) == 16,
    "Invalid IDT entry"
);

static struct gate idt[IDT_ENTRIES]
    DATA = {0};

static unsigned char transition_stack[16384]
    DATA __attribute__((aligned(16))) = {0};

static bool ready DATA = false;

uintptr_t user_old_fault[32]
    DATA = {0};

uintptr_t user_old_timer DATA = 0;

extern const uintptr_t user_fault_stubs[32];

extern void unhandled_interrupt_entry(void);
extern void user_timer_stub(void);
extern void user_syscall_stub(void);

static uintptr_t gate_address(struct gate g)
{
    return
        (uintptr_t)g.low |
        ((uintptr_t)g.mid << 16) |
        ((uintptr_t)g.high << 32);
}

static void gate_target(
    struct gate *g,
    uintptr_t address
)
{
    g->low = (uint16_t)address;

    g->mid = (uint16_t)(address >> 16);

    g->high = (uint32_t)(address >> 32);
}

static bool valid_gate(
    struct gate g,
    uint16_t cs
)
{
    return g.selector == cs &&
           (g.attr & 0x9f) == 0x8e &&
           g.ist == 0 &&
           !g.zero &&
           gate_address(g);
}

static uint64_t irq_save(void)
{
    uint64_t flags;

    __asm__ volatile(
        "pushfq; popq %0; cli"
        : "=r"(flags)
        :
        : "memory"
    );

    return flags;
}

static void irq_restore(uint64_t flags)
{
    __asm__ volatile(
        "pushq %0; popfq"
        :
        : "r"(flags)
        : "memory", "cc"
    );
}

static bool descriptors_supported(void)
{
    struct idtr gdtr;

    uint16_t ldt;

    __asm__ volatile(
        "sgdt %0"
        : "=m"(gdtr)
    );

    __asm__ volatile(
        "sldt %0"
        : "=r"(ldt)
    );

    if (ldt || !gdtr.base)
        return false;

    size_t bytes = (size_t)gdtr.limit + 1;

    if (bytes % 8)
        return false;

    const uint64_t *gdt =
        (const uint64_t *)(uintptr_t)gdtr.base;

    /*
     * Existing boot descriptors must not
     * expose additional userspace segments.
     */
    for (size_t i = 1; i < bytes / 8; i++) {
        uint64_t d = gdt[i];

        bool present = (d >> 47) & 1;

        unsigned dpl = (d >> 45) & 3;

        if (present && dpl == 3)
            return false;
    }

    return true;
}

bool user_runtime_init(
    const struct user_runtime_config *c
)
{
    if (ready ||
        !c ||
        !c->putc ||
        !c->timer_tick_eoi ||
        c->timer_vector < 32 ||
        c->timer_vector >= IDT_ENTRIES ||
        c->timer_vector == SYSCALL_VECTOR) {

        return false;
    }

    uint64_t flags = irq_save();

    struct idtr old;

    uint16_t cs;

    bool success = false;

    __asm__ volatile(
        "sidt %0"
        : "=m"(old)
    );

    __asm__ volatile(
        "mov %%cs, %0"
        : "=r"(cs)
    );

    if (old.limit != sizeof(idt) - 1 ||
        !old.base ||
        !descriptors_supported()) {

        goto done;
    }

    const struct gate *source =
        (const struct gate *)(uintptr_t)old.base;

    /*
     * Preserve all current interrupt handlers.
     */
    for (unsigned i = 0; i < IDT_ENTRIES; i++) {
        idt[i] = source[i];

        if (!(idt[i].attr & 0x80))
            continue;

        if (idt[i].ist != 0)
            goto done;

        /*
         * No existing userspace-callable gates
         * except breakpoint and overflow.
         */
        if ((idt[i].attr & 0x60) != 0 &&
            i != 3 &&
            i != 4) {

            goto done;
        }
    }

    if (((idt[SYSCALL_VECTOR].attr & 0x80) &&
         gate_address(idt[SYSCALL_VECTOR]) !=
             (uintptr_t)unhandled_interrupt_entry) ||
        !valid_gate(idt[c->timer_vector], cs)) {

        goto done;
    }

    /*
     * Install userspace exception adapters.
     *
     * Keep NMI, double-fault and machine-check
     * handling with the existing kernel.
     */
    for (unsigned i = 0; i < 32; i++) {
        if (i == 2 || i == 8 || i == 18)
            continue;

        if (!valid_gate(idt[i], cs))
            goto done;

        user_old_fault[i] =
            gate_address(idt[i]);

        gate_target(
            &idt[i],
            user_fault_stubs[i]
        );
    }

    /*
     * Preserve the original timer handler
     * for Ring 0 interrupts.
     */
    user_old_timer =
        gate_address(idt[c->timer_vector]);

    gate_target(
        &idt[c->timer_vector],
        (uintptr_t)user_timer_stub
    );

    /*
     * Register the NullOS syscall gate.
     *
     * 0xEE:
     * Present, DPL 3, interrupt gate.
     */
    idt[SYSCALL_VECTOR] =
        (struct gate){
            .selector = cs,
            .attr = 0xee
        };

    gate_target(
        &idt[SYSCALL_VECTOR],
        (uintptr_t)user_syscall_stub
    );

    struct user_backend backend;

    if (!user_space_init(
            &c->physical,
            &backend
        )) {

        goto done;
    }

    backend.putc = c->putc;

    backend.timer_tick_eoi =
        c->timer_tick_eoi;

    /*
     * Install the Ring 3 descriptors and
     * dedicated kernel transition stack.
     */
    if (!user_mode_init(
            (uintptr_t)transition_stack
            + sizeof(transition_stack)
        )) {

        goto done;
    }

    if (!user_tasks_init(&backend))
        goto done;

    struct idtr next = {
        (uint16_t)(sizeof(idt) - 1),
        (uintptr_t)idt
    };

    /*
     * Activate the new interrupt table.
     */
    __asm__ volatile(
        "lidt %0"
        :
        : "m"(next)
        : "memory"
    );

    ready = true;

    success = true;

done:

    irq_restore(flags);

    return success;
}

bool user_runtime_run(unsigned tick_budget)
{
    if (!ready || !tick_budget)
        return false;

    uint64_t flags = irq_save();

    bool ran = user_tasks_run(tick_budget);

    irq_restore(flags);

    return ran;
}

bool user_trap_dispatch(
    struct user_frame *frame,
    unsigned event
)
{
    /*
     * Events 32–63 represent CPU exceptions.
     */
    if (event >= 32)
        return user_task_fault(frame, event - 32);

    return user_trap(frame, event);
}
#include "user_task.h"

#include "../arch/x86_64/user_mode.h"
#include "../arch/x86_64/exceptions.h"

#define DATA __attribute__((section(".data")))

#define QUANTUM 5u
#define WRITE_MAX 256u

enum {
    SYS_WRITE = 1,
    SYS_GETTID = 2,
    SYS_YIELD = 3,
    SYS_EXIT = 4
};

struct task {
    struct user_task_info info;

    struct user_frame frame;

    void *space;
};

static struct task tasks[USER_TASK_MAX]
    DATA = {0};

static struct user_backend ops
    DATA = {0};

static struct elf_plan plan
    DATA = {0};

static struct task *active
    DATA = 0;

static uint64_t next_id DATA = 1;

static size_t cursor DATA = USER_TASK_MAX - 1;

static unsigned ticks DATA = 0;
static unsigned remaining DATA = 0;

static bool ready DATA = false;

extern void user_session_enter(
    const struct user_frame *
);

_Static_assert(
    sizeof(struct user_frame) == 160,
    "Invalid register frame size"
);

_Static_assert(
    offsetof(struct user_frame, rip) == 120,
    "Invalid RIP offset"
);

_Static_assert(
    offsetof(struct user_frame, cs) == 128,
    "Invalid CS offset"
);

bool user_tasks_init(
    const struct user_backend *b
)
{
    if (ready || !b ||
        !b->create ||
        !b->destroy ||
        !b->map_zero ||
        !b->load ||
        !b->read ||
        !b->activate ||
        !b->putc ||
        !b->timer_tick_eoi ||
        !user_mode_ready()) {

        return false;
    }

    ops = *b;

    ready = true;

    return true;
}

static struct task *find(uint64_t id)
{
    for (size_t i = 0; i < USER_TASK_MAX; i++) {
        if (tasks[i].info.state != USER_UNUSED &&
            tasks[i].info.id == id) {

            return &tasks[i];
        }
    }

    return 0;
}

bool user_task_spawn(
    const char *name,
    const void *image,
    size_t size,
    uint64_t *id
)
{
    if (!ready ||
        active ||
        !name ||
        !*name ||
        !id ||
        next_id == UINT64_MAX ||
        !elf_parse(image, size, &plan)) {

        return false;
    }

    struct task *t = 0;

    for (size_t i = 0; i < USER_TASK_MAX; i++) {
        if (tasks[i].info.state == USER_UNUSED) {
            t = &tasks[i];
            break;
        }
    }

    if (!t)
        return false;

    void *space = ops.create();

    if (!space)
        return false;

    /*
     * Map executable segments.
     */
    for (size_t i = 0; i < plan.count; i++) {
        const struct elf_segment *s =
            &plan.segments[i];

        if (!ops.map_zero(
                space,
                s->page_base,
                s->page_size,
                s->permissions
            ) ||
            (s->file_size && !ops.load(
                space,
                s->address,
                (const unsigned char *)image + s->offset,
                s->file_size
            ))) {

            goto fail;
        }
    }

    /*
     * Allocate userspace stack.
     */
    if (!ops.map_zero(
            space,
            USER_STACK_BASE,
            USER_STACK_SIZE,
            USER_R | USER_W
        )) {

        goto fail;
    }

    struct user_mode_frame entry;

    if (!user_mode_build_frame(
            plan.entry,
            USER_TOP,
            &entry
        )) {

        goto fail;
    }

    *t = (struct task){0};

    t->frame.rip = entry.rip;
    t->frame.cs = entry.cs;
    t->frame.rflags = entry.rflags;
    t->frame.rsp = entry.rsp;
    t->frame.ss = entry.ss;

    t->space = space;

    t->info.id = next_id++;

    size_t n = 0;

    while (n < USER_NAME_MAX && name[n]) {
        t->info.name[n] = name[n];
        n++;
    }

    t->info.name[n] = 0;

    t->info.state = USER_READY;

    *id = t->info.id;

    return true;

fail:

    ops.destroy(space);

    return false;
}

size_t user_task_snapshot(
    struct user_task_info *out,
    size_t capacity
)
{
    if (!out)
        return 0;

    size_t n = 0;

    for (size_t i = 0;
         i < USER_TASK_MAX && n < capacity;
         i++) {

        if (tasks[i].info.state != USER_UNUSED)
            out[n++] = tasks[i].info;
    }

    return n;
}

bool user_task_stop(uint64_t id)
{
    struct task *t = find(id);

    if (active || !t ||
        t->info.state != USER_READY) {

        return false;
    }

    t->info.status = -1;
    t->info.state = USER_EXITED;

    return true;
}

bool user_task_reap(uint64_t id)
{
    struct task *t = find(id);

    if (active || !t ||
        t->info.state != USER_EXITED) {

        return false;
    }

    ops.destroy(t->space);

    *t = (struct task){0};

    return true;
}

static struct task *pick(void)
{
    for (size_t i = 1; i <= USER_TASK_MAX; i++) {
        size_t j = (cursor + i) % USER_TASK_MAX;

        if (tasks[j].info.state == USER_READY) {
            cursor = j;

            return &tasks[j];
        }
    }

    return 0;
}

static void activate(struct task *t)
{
    active = t;

    ticks = 0;

    if (t)
        t->info.state = USER_RUNNING;

    ops.activate(t ? t->space : 0);
}

bool user_tasks_run(unsigned tick_budget)
{
    if (!ready || active || !tick_budget)
        return false;

    struct task *t = pick();

    if (!t)
        return false;

    /*
     * The caller must disable interrupts before
     * entering and restore them after returning.
     */
    remaining = tick_budget;

    activate(t);

    user_session_enter(&t->frame);

    /*
     * The trap path has restored the kernel
     * address space at this point.
     */
    return true;
}

static bool switch_task(
    struct user_frame *frame,
    bool exit
)
{
    if (!exit) {
        active->frame = *frame;

        active->info.state = USER_READY;
    } else {
        active->info.state = USER_EXITED;
    }

    struct task *t = pick();

    activate(t);

    if (!t)
        return false;

    *frame = t->frame;

    return true;
}

/*
 * Console output syscall.
 */
static int64_t sys_write(
    uint64_t address,
    uint64_t length
)
{
    char buffer[WRITE_MAX];

    if (length > WRITE_MAX)
        return -22;

    if (!length)
        return 0;

    if (address < USER_BASE ||
        address >= USER_TOP ||
        length > USER_TOP - address ||
        !ops.read(
            active->space,
            address,
            buffer,
            (size_t)length
        )) {

        return -14;
    }

    for (size_t i = 0; i < (size_t)length; i++) {
        unsigned char c = (unsigned char)buffer[i];

        /*
         * Limit output to printable characters,
         * tabs and newlines.
         */
        ops.putc(
            (c == '\n' ||
             c == '\t' ||
             (c >= 32 && c <= 126))
                ? (char)c
                : '?'
        );
    }

    return (int64_t)length;
}

/*
 * Event 0: Timer interrupt.
 * Event 1: System call.
 *
 * Return true to resume a user or kernel frame.
 * Return false to leave the userspace session.
 */
bool user_trap(
    struct user_frame *frame,
    unsigned event
)
{
    if (event == 0) {
        if (!ready)
            kernel_panic("User timer installed too early");

        ops.timer_tick_eoi();

        /*
         * Do not preempt Ring 0 execution.
         */
        if ((frame->cs & 3) != 3)
            return true;

        if (!active)
            kernel_panic("Unexpected user timer");

        /*
         * Return control to the shell when
         * the session's time budget expires.
         */
        if (--remaining == 0) {
            active->frame = *frame;

            active->info.state = USER_READY;

            activate(0);

            return false;
        }

        if (++ticks < QUANTUM)
            return true;

        return switch_task(frame, false);
    }

    if (event != 1 ||
        !ready ||
        !active ||
        (frame->cs & 3) != 3) {

        kernel_panic("Unexpected user syscall");
    }

    switch (frame->rax) {
        case SYS_WRITE:

            frame->rax = (uint64_t)sys_write(
                frame->rdi,
                frame->rsi
            );

            break;

        case SYS_GETTID:

            frame->rax = active->info.id;

            break;

        case SYS_YIELD:

            frame->rax = 0;

            return switch_task(frame, false);

        case SYS_EXIT:

            active->info.status =
                (int64_t)(uint32_t)frame->rdi;

            return switch_task(frame, true);

        default:

            /*
             * Unknown syscall.
             */
            frame->rax = (uint64_t)-38;

            break;
    }

    return true;
}

/*
 * Called by the future Ring 3 exception adapter.
 */
bool user_task_fault(
    struct user_frame *frame,
    unsigned vector
)
{
    if (!ready ||
        !active ||
        !frame ||
        (frame->cs & 3) != 3 ||
        vector > 31) {

        kernel_panic("Unexpected user exception frame");
    }

    active->info.status =
        -128 - (int64_t)vector;

    return switch_task(frame, true);
}
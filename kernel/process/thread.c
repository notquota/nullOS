#include "thread.h"
#include "../mm/pageheap.h"
#include "../arch/x86_64/exceptions.h"

#define DATA __attribute__((section(".data")))
#define CANARY UINT64_C(0x4e554c4c5354414b)

struct thread_record {
    struct thread_info info;
    struct thread_context context;

    thread_entry_t entry;

    void *argument;
    void *stack;
};

static struct thread_record threads[THREAD_MAX]
    DATA = {0};

static thread_id_t next_tid DATA = 2;

static struct thread_record *current DATA = 0;

extern void context_switch(
    struct thread_context *previous,
    const struct thread_context *next
);

_Static_assert(sizeof(uintptr_t) == 8, "x86-64 required");
_Static_assert(sizeof(struct thread_context) == 56, "Context size");

_Static_assert(offsetof(struct thread_context, rsp) == 0, "RSP");
_Static_assert(offsetof(struct thread_context, rbx) == 8, "RBX");
_Static_assert(offsetof(struct thread_context, rbp) == 16, "RBP");
_Static_assert(offsetof(struct thread_context, r12) == 24, "R12");
_Static_assert(offsetof(struct thread_context, r13) == 32, "R13");
_Static_assert(offsetof(struct thread_context, r14) == 40, "R14");
_Static_assert(offsetof(struct thread_context, r15) == 48, "R15");

static struct thread_record *find(thread_id_t tid)
{
    for (size_t i = 0; i < THREAD_MAX; i++) {
        if (threads[i].info.state != THREAD_UNUSED &&
            threads[i].info.tid == tid) {
            return &threads[i];
        }
    }

    return 0;
}

static void set_name(char *dst, const char *src)
{
    size_t i = 0;

    while (i < THREAD_NAME_MAX && src[i]) {
        dst[i] = src[i];
        i++;
    }

    dst[i] = 0;
}

static bool stack_ok(const struct thread_record *t)
{
    if (!t || !t->stack)
        return false;

    const uint64_t *p = t->stack;

    return p[0] == CANARY &&
           p[1] == ~CANARY;
}

static void check_stack(const struct thread_record *t)
{
    if (t != &threads[0] && !stack_ok(t))
        kernel_panic("Thread stack corruption");
}

static _Noreturn void trampoline(void)
{
    current->entry(current->argument);

    thread_exit();
}

bool thread_initialized(void)
{
    return current != 0;
}

bool thread_init(void)
{
    struct process_info p;
    struct pageheap_stats stats;

    if (current)
        return true;

    if (!process_get(1, &p) ||
        p.state != PROCESS_RUNNING ||
        !pageheap_get_stats(&stats)) {
        return false;
    }

    threads[0].info.tid = THREAD_BOOT_ID;
    threads[0].info.owner = 1;
    threads[0].info.state = THREAD_RUNNING;

    set_name(threads[0].info.name, "kernel");

    current = &threads[0];

    return true;
}

thread_id_t thread_current(void)
{
    return current ? current->info.tid : 0;
}

bool thread_create(
    const char *name,
    thread_entry_t entry,
    void *argument,
    thread_id_t *tid
)
{
    if (!current || !name || !*name ||
        !entry || !tid || next_tid == UINT64_MAX) {
        return false;
    }

    for (size_t i = 1; i < THREAD_MAX; i++) {
        struct thread_record *t = &threads[i];

        if (t->info.state != THREAD_UNUSED)
            continue;

        void *stack = kvmalloc(THREAD_STACK_SIZE);

        if (!stack)
            return false;

        *t = (struct thread_record){0};

        uint64_t *guard = stack;

        guard[0] = CANARY;
        guard[1] = ~CANARY;

        uintptr_t top =
            ((uintptr_t)stack + THREAD_STACK_SIZE)
            & ~(uintptr_t)15;

        uintptr_t *sp = (uintptr_t *)top;

        *--sp = 0;
        *--sp = (uintptr_t)trampoline;

        t->stack = stack;
        t->context.rsp = (uintptr_t)sp;

        t->entry = entry;
        t->argument = argument;

        t->info.tid = next_tid++;
        t->info.owner = 1;
        t->info.stack_bytes = THREAD_STACK_SIZE;

        set_name(t->info.name, name);

        t->info.state = THREAD_PREPARED;

        *tid = t->info.tid;

        return true;
    }

    return false;
}

static bool release(
    thread_id_t tid,
    enum thread_state state
)
{
    struct thread_record *t = find(tid);

    if (current != &threads[0] ||
        !t || t == current ||
        t->info.state != state) {
        return false;
    }

    check_stack(t);

    if (!kvfree(t->stack))
        return false;

    *t = (struct thread_record){0};

    return true;
}

bool thread_discard(thread_id_t tid)
{
    return release(tid, THREAD_PREPARED);
}

bool thread_reap(thread_id_t tid)
{
    return release(tid, THREAD_EXITED);
}

bool thread_stack_ok(thread_id_t tid)
{
    return stack_ok(find(tid));
}

bool thread_get(
    thread_id_t tid,
    struct thread_info *out
)
{
    struct thread_record *t = find(tid);

    if (!t || !out)
        return false;

    *out = t->info;

    return true;
}

size_t thread_snapshot(
    struct thread_info *out,
    size_t capacity
)
{
    if (!out)
        return 0;

    size_t n = 0;

    for (size_t i = 0;
         i < THREAD_MAX && n < capacity;
         i++) {

        if (threads[i].info.state != THREAD_UNUSED)
            out[n++] = threads[i].info;
    }

    return n;
}

const char *thread_state_name(enum thread_state state)
{
    switch (state) {
        case THREAD_UNUSED:
            return "unused";

        case THREAD_PREPARED:
            return "prepared";

        case THREAD_READY:
            return "ready";

        case THREAD_RUNNING:
            return "running";

        case THREAD_BLOCKED:
            return "blocked";

        case THREAD_EXITED:
            return "exited";

        default:
            return "unknown";
    }
}

bool thread_run(thread_id_t tid)
{
    struct thread_record *t = find(tid);

    if (current != &threads[0] || !t ||
        (t->info.state != THREAD_PREPARED &&
         t->info.state != THREAD_READY)) {
        return false;
    }

    check_stack(t);

    struct thread_record *boot = current;

    boot->info.state = THREAD_READY;

    t->info.state = THREAD_RUNNING;

    current = t;

    context_switch(
        &boot->context,
        &t->context
    );

    check_stack(t);

    return true;
}

bool thread_yield(void)
{
    if (!current || current == &threads[0])
        return false;

    struct thread_record *t = current;

    check_stack(t);

    t->info.state = THREAD_READY;

    current = &threads[0];

    current->info.state = THREAD_RUNNING;

    context_switch(
        &t->context,
        &current->context
    );

    check_stack(t);

    return true;
}

_Noreturn void thread_exit(void)
{
    if (!current || current == &threads[0])
        kernel_panic("Cannot exit boot thread");

    struct thread_record *t = current;

    check_stack(t);

    t->info.state = THREAD_EXITED;

    current = &threads[0];

    current->info.state = THREAD_RUNNING;

    context_switch(
        &t->context,
        &current->context
    );

    kernel_panic("Exited thread resumed");
}

static void test_worker(void *argument)
{
    unsigned *step = argument;

    *step = 1;

    if (!thread_yield())
        kernel_panic("Yield test failed");

    *step = 2;
}

bool thread_self_test(void)
{
    unsigned step = 0;

    thread_id_t tid;

    struct thread_info info;

    if (thread_current() != THREAD_BOOT_ID ||
        !thread_create(
            "thread-test",
            test_worker,
            &step,
            &tid
        )) {
        return false;
    }

    if (!thread_run(tid) ||
        step != 1 ||
        !thread_get(tid, &info) ||
        info.state != THREAD_READY) {

        kernel_panic("Context switch test failed");
    }

    if (!thread_run(tid) ||
        step != 2 ||
        !thread_get(tid, &info) ||
        info.state != THREAD_EXITED) {

        kernel_panic("Thread exit test failed");
    }

    return thread_reap(tid);
}
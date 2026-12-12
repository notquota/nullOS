#include "scheduler.h"
#include "../arch/x86_64/exceptions.h"

#define DATA __attribute__((section(".data")))

static thread_id_t cursor DATA = THREAD_BOOT_ID;

static bool ready DATA = false;

static struct thread_info listing[THREAD_MAX]
    DATA = {0};

bool scheduler_init(void)
{
    if (thread_current() != THREAD_BOOT_ID)
        return false;

    cursor = THREAD_BOOT_ID;

    ready = true;

    return true;
}

bool scheduler_step(void)
{
    if (!ready ||
        thread_current() != THREAD_BOOT_ID) {
        return false;
    }

    size_t count = thread_snapshot(
        listing,
        THREAD_MAX
    );

    thread_id_t first = 0;
    thread_id_t next = 0;

    for (size_t i = 0; i < count; i++) {
        struct thread_info *t = &listing[i];

        if (t->tid == THREAD_BOOT_ID ||
            (t->state != THREAD_READY &&
             t->state != THREAD_PREPARED)) {
            continue;
        }

        if (!first || t->tid < first)
            first = t->tid;

        if (t->tid > cursor &&
            (!next || t->tid < next)) {
            next = t->tid;
        }
    }

    if (!next)
        next = first;

    if (!next)
        return false;

    cursor = next;

    return thread_run(next);
}

size_t scheduler_run(size_t budget)
{
    size_t ran = 0;

    while (ran < budget && scheduler_step())
        ran++;

    return ran;
}

struct demo {
    unsigned *trace;
    unsigned *pos;
    unsigned id;
};

static void demo_worker(void *argument)
{
    struct demo *d = argument;

    d->trace[(*d->pos)++] = d->id;

    if (!thread_yield())
        kernel_panic("Scheduler yield failed");

    d->trace[(*d->pos)++] = d->id;
}

bool scheduler_self_test(void)
{
    if (!ready ||
        thread_current() != THREAD_BOOT_ID) {
        return false;
    }

    if (thread_snapshot(listing, THREAD_MAX) != 1)
        return false;

    unsigned trace[4] = {0};
    unsigned pos = 0;

    struct demo a = {trace, &pos, 1};
    struct demo b = {trace, &pos, 2};

    thread_id_t ta;
    thread_id_t tb;

    if (!thread_create(
        "test-a",
        demo_worker,
        &a,
        &ta
    )) {
        return false;
    }

    if (!thread_create(
        "test-b",
        demo_worker,
        &b,
        &tb
    )) {
        thread_discard(ta);
        return false;
    }

    if (scheduler_run(4) != 4 ||
        pos != 4 ||
        !(
            (trace[0] == 1 &&
             trace[1] == 2 &&
             trace[2] == 1 &&
             trace[3] == 2)
            ||
            (trace[0] == 2 &&
             trace[1] == 1 &&
             trace[2] == 2 &&
             trace[3] == 1)
        )) {

        kernel_panic("Round-robin test failed");
    }

    bool ra = thread_reap(ta);
    bool rb = thread_reap(tb);

    return ra && rb;
}
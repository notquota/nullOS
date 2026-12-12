#ifndef NULLOS_THREAD_H
#define NULLOS_THREAD_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "process.h"

#define THREAD_MAX        64u
#define THREAD_NAME_MAX   31u
#define THREAD_STACK_SIZE (16u * 1024u)
#define THREAD_BOOT_ID    UINT64_C(1)

typedef uint64_t thread_id_t;
typedef void (*thread_entry_t)(void *);

enum thread_state {
    THREAD_UNUSED = 0,
    THREAD_PREPARED,
    THREAD_READY,
    THREAD_RUNNING,
    THREAD_BLOCKED,
    THREAD_EXITED
};

struct thread_context {
    uintptr_t rsp;
    uintptr_t rbx;
    uintptr_t rbp;
    uintptr_t r12;
    uintptr_t r13;
    uintptr_t r14;
    uintptr_t r15;
};

struct thread_info {
    thread_id_t tid;
    process_id_t owner;

    enum thread_state state;

    size_t stack_bytes;

    char name[THREAD_NAME_MAX + 1];
};

bool thread_init(void);
bool thread_initialized(void);

bool thread_create(
    const char *name,
    thread_entry_t entry,
    void *argument,
    thread_id_t *tid
);

bool thread_discard(thread_id_t tid);
bool thread_stack_ok(thread_id_t tid);

bool thread_get(
    thread_id_t tid,
    struct thread_info *out
);

size_t thread_snapshot(
    struct thread_info *out,
    size_t capacity
);

const char *thread_state_name(
    enum thread_state state
);

thread_id_t thread_current(void);

bool thread_run(thread_id_t tid);
bool thread_yield(void);

_Noreturn void thread_exit(void);

bool thread_reap(thread_id_t tid);

bool thread_self_test(void);

#endif
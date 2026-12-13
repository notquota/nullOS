#ifndef NULLOS_USER_TASK_H
#define NULLOS_USER_TASK_H

#include "elf.h"

#define USER_TASK_MAX 16u
#define USER_NAME_MAX 31u

struct user_frame {
    uint64_t r15;
    uint64_t r14;
    uint64_t r13;
    uint64_t r12;
    uint64_t r11;
    uint64_t r10;
    uint64_t r9;
    uint64_t r8;

    uint64_t rbp;
    uint64_t rdi;
    uint64_t rsi;
    uint64_t rdx;
    uint64_t rcx;
    uint64_t rbx;
    uint64_t rax;

    uint64_t rip;
    uint64_t cs;
    uint64_t rflags;
    uint64_t rsp;
    uint64_t ss;
};

enum user_task_state {
    USER_UNUSED,
    USER_READY,
    USER_RUNNING,
    USER_EXITED
};

struct user_task_info {
    uint64_t id;

    enum user_task_state state;

    int64_t status;

    char name[USER_NAME_MAX + 1];
};

/*
 * Address-space and hardware integration.
 *
 * All address spaces must share the same
 * supervisor-only kernel mappings.
 */
struct user_backend {
    void *(*create)(void);

    void (*destroy)(void *);

    bool (*map_zero)(
        void *,
        uint64_t,
        uint64_t,
        unsigned
    );

    bool (*load)(
        void *,
        uint64_t,
        const void *,
        size_t
    );

    bool (*read)(
        void *,
        uint64_t,
        void *,
        size_t
    );

    /*
     * NULL selects the boot kernel address space.
     */
    void (*activate)(void *);

    void (*putc)(char);

    void (*timer_tick_eoi)(void);
};

typedef void *(*clone9_fn)(void *);
void user_set_clone9(clone9_fn);

typedef bool (*copyout813_fn)(void *,uint64_t,const void *,size_t);
void user_set_copyout813(copyout813_fn fn);

bool user_tasks_init(
    const struct user_backend *
);

bool user_task_spawn(
    const char *,
    const void *,
    size_t,
    uint64_t *
);

size_t user_task_snapshot(
    struct user_task_info *,
    size_t
);

bool user_task_stop(uint64_t);

bool user_task_reap(uint64_t);

bool user_tasks_run(unsigned tick_budget);

bool user_trap(
    struct user_frame *,
    unsigned
);

bool user_task_fault(
    struct user_frame *,
    unsigned vector
);

#endif
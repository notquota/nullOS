#ifndef NULLOS_PROCESS_H
#define NULLOS_PROCESS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define PROCESS_MAX 64u
#define PROCESS_NAME_MAX 31u

#define PROCESS_KERNEL_PID UINT64_C(1)

typedef uint64_t process_id_t;


/* Process lifecycle states */

enum process_state {
    PROCESS_UNUSED = 0,
    PROCESS_NEW,
    PROCESS_READY,
    PROCESS_RUNNING,
    PROCESS_BLOCKED,
    PROCESS_ZOMBIE
};


/* Process Control Block */

struct process_info {
    process_id_t pid;
    process_id_t parent;

    uint32_t uid;

    enum process_state state;

    int exit_status;

    char name[PROCESS_NAME_MAX + 1];
};


/* Initialization */

bool process_init(void);

bool process_initialized(void);


/* Process management */

bool process_create(
    process_id_t parent,
    const char *name,
    process_id_t *pid
);

bool process_ready(process_id_t pid);

bool process_block(process_id_t pid);

bool process_exit(
    process_id_t pid,
    int status
);

bool process_reap(
    process_id_t parent,
    process_id_t child,
    int *status
);


/* Process information */

bool process_get(
    process_id_t pid,
    struct process_info *out
);

size_t process_snapshot(
    struct process_info *out,
    size_t capacity
);

const char *process_state_name(
    enum process_state state
);

bool process_self_test(void);

#endif
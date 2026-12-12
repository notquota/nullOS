#include "process.h"

#define DATA __attribute__((section(".data")))


/* Global process table */

static struct process_info table[PROCESS_MAX]
    DATA = {0};

static process_id_t next_pid DATA = 2;

static bool initialized DATA = false;


/* Find a process by its PID */

static struct process_info *find(
    process_id_t pid
)
{
    if (!initialized || !pid)
        return NULL;

    for (unsigned i = 0; i < PROCESS_MAX; ++i) {

        if (table[i].state != PROCESS_UNUSED &&
            table[i].pid == pid)
            return &table[i];
    }

    return NULL;
}


/* Validate and copy a process name */

static bool copy_name(
    char out[PROCESS_NAME_MAX + 1],
    const char *name
)
{
    if (!name || !*name)
        return false;

    size_t i = 0;

    while (i < PROCESS_NAME_MAX && name[i]) {

        unsigned char ch =
            (unsigned char)name[i];

        if (ch < 32 || ch > 126)
            return false;

        out[i++] = (char)ch;
    }

    if (name[i])
        return false;

    out[i] = '\0';

    return true;
}


/* Initialize the process manager */

bool process_init(void)
{
    if (initialized)
        return false;

    table[0] = (struct process_info) {
        .pid = PROCESS_KERNEL_PID,
        .parent = 0,
        .uid = 0,
        .state = PROCESS_RUNNING,
        .name = "kernel"
    };

    initialized = true;

    return true;
}

bool process_initialized(void)
{
    return initialized;
}


/* Create a new process record */

bool process_create(
    process_id_t parent,
    const char *name,
    process_id_t *pid
)
{
    struct process_info *p = find(parent);

    if (!p ||
        !pid ||
        !next_pid ||
        p->state == PROCESS_ZOMBIE)
        return false;

    struct process_info record = {0};

    if (!copy_name(record.name, name))
        return false;

    for (unsigned i = 0; i < PROCESS_MAX; ++i) {

        if (table[i].state != PROCESS_UNUSED)
            continue;

        record.pid = next_pid++;
        record.parent = parent;
        record.uid = p->uid;
        record.state = PROCESS_NEW;

        table[i] = record;

        *pid = record.pid;

        return true;
    }

    return false;
}


/* Mark a process as ready */

bool process_ready(process_id_t pid)
{
    struct process_info *p = find(pid);

    if (!p ||
        (p->state != PROCESS_NEW &&
         p->state != PROCESS_BLOCKED))
        return false;

    p->state = PROCESS_READY;

    return true;
}


/* Block a ready process */

bool process_block(process_id_t pid)
{
    struct process_info *p = find(pid);

    if (!p || p->state != PROCESS_READY)
        return false;

    p->state = PROCESS_BLOCKED;

    return true;
}


/* Terminate an inactive process */

bool process_exit(
    process_id_t pid,
    int status
)
{
    struct process_info *p = find(pid);

    if (!p ||
        pid == PROCESS_KERNEL_PID ||
        p->state == PROCESS_RUNNING ||
        p->state == PROCESS_ZOMBIE)
        return false;

    p->exit_status = status;
    p->state = PROCESS_ZOMBIE;


    /*
     * Reparent orphaned processes
     * to the kernel.
     */

    for (unsigned i = 0; i < PROCESS_MAX; ++i) {

        if (table[i].state != PROCESS_UNUSED &&
            table[i].parent == pid) {

            table[i].parent = PROCESS_KERNEL_PID;
        }
    }

    return true;
}


/* Reap a terminated process */

bool process_reap(
    process_id_t parent,
    process_id_t child,
    int *status
)
{
    struct process_info *p = find(parent);
    struct process_info *c = find(child);

    if (!p ||
        p->state == PROCESS_ZOMBIE ||
        !c ||
        c->state != PROCESS_ZOMBIE ||
        c->parent != parent)
        return false;

    if (status)
        *status = c->exit_status;

    *c = (struct process_info){0};

    return true;
}


/* Retrieve process information */

bool process_get(
    process_id_t pid,
    struct process_info *out
)
{
    struct process_info *p = find(pid);

    if (!p || !out)
        return false;

    *out = *p;

    return true;
}


/* Retrieve a snapshot of the process table */

size_t process_snapshot(
    struct process_info *out,
    size_t capacity
)
{
    if (!initialized)
        return 0;

    size_t count = 0;

    for (unsigned i = 0; i < PROCESS_MAX; ++i) {

        if (table[i].state == PROCESS_UNUSED)
            continue;

        if (out && count < capacity)
            out[count] = table[i];

        ++count;
    }

    return count;
}


/* Human-readable process states */

const char *process_state_name(
    enum process_state state
)
{
    switch (state) {

        case PROCESS_UNUSED:
            return "UNUSED";

        case PROCESS_NEW:
            return "NEW";

        case PROCESS_READY:
            return "READY";

        case PROCESS_RUNNING:
            return "RUNNING";

        case PROCESS_BLOCKED:
            return "BLOCKED";

        case PROCESS_ZOMBIE:
            return "ZOMBIE";

        default:
            return "UNKNOWN";
    }
}


/* Process manager self-test */

bool process_self_test(void)
{
    if (!initialized)
        return false;

    size_t before =
        process_snapshot(NULL, 0);

    process_id_t pid;

    struct process_info p;

    int status = 0;

    if (!process_create(
            PROCESS_KERNEL_PID,
            "pcb-test",
            &pid
        ))
        return false;

    bool ok =
        process_get(pid, &p) &&

        p.state == PROCESS_NEW &&

        p.parent == PROCESS_KERNEL_PID &&

        process_ready(pid) &&

        process_block(pid) &&

        process_ready(pid) &&

        !process_ready(pid);

    if (!process_exit(pid, 42))
        return false;

    if (!process_reap(
            PROCESS_KERNEL_PID,
            pid,
            &status
        ))
        return false;

    return ok &&
        status == 42 &&
        !process_get(pid, &p) &&
        process_snapshot(NULL, 0) == before;
}
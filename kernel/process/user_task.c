#include "native.h"

#include "../arch/x86_64/user_mode.h"
#include "../arch/x86_64/exceptions.h"

#define DATA __attribute__((section(".data")))

#define QUANTUM 5u
#define WRITE_MAX 256u

enum {
    SYS_WRITE = 1,
    SYS_GETTID = 2,
    SYS_YIELD = 3,
    SYS_EXIT = 4,
    SYS_INPUT = 5
};

enum { FD9=12, PIPE9=4096 };
enum kind9 { NONE9,IN9,CON9,FILE9,PR9,PW9 };
struct desc9 { unsigned refs,kind,flags; uint64_t pos; };
struct group9 {
    struct desc9 desc[FD9*2];
    uint8_t pipe[PIPE9];
    unsigned head,count;

    struct io9 *out;
    int (*key)(void);
    void (*term)(char);
};
struct task {
    struct user_task_info info;

    struct user_frame frame;

    void *space;
    bool input,compat813;
    unsigned bytes,printed;
    uint64_t parent,child;
    struct group9 *group;
    struct desc9 *fd[FD9];
};

static struct group9 groups[USER_TASK_MAX] DATA={0};
static clone9_fn clone_cb DATA=0;
static void close9(struct task *t,unsigned i){
    if(t->fd[i]){t->fd[i]->refs--;t->fd[i]=0;}
}
static void release9(struct task *t);
static struct task tasks[USER_TASK_MAX]
    DATA = {0};

static struct user_backend ops
    DATA = {0};



static struct task *active
    DATA = 0;

static uint64_t next_id DATA = 1;

static size_t cursor DATA = USER_TASK_MAX - 1;

static unsigned ticks DATA = 0;
static unsigned remaining DATA = 0;

static bool ready DATA = false;
void user_set_clone9(clone9_fn fn){if(!ready) clone_cb=fn;}

static copyout813_fn copyout813 DATA=0;
void user_set_copyout813(copyout813_fn fn)
{
    if(!ready) copyout813=fn;
}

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

bool user_task_spawn(const char *name,const void *image,size_t size,uint64_t *id)
{
    const struct args89 a={.count=1,.argv={name}};
    return spawn89(image,size,&a,id);
}

bool spawn89(const void *image,size_t size,const struct args89 *args,uint64_t *id)
{
    if(!ready || active || !args || !args->count || !args->argv[0] || !*args->argv[0] ||
       !image || !id || next_id==UINT64_MAX) return false;
    const char *name=args->argv[0];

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

    struct info89 info;
    uint64_t stack;
    if(args->compat813 && !copyout813) goto fail;
    if(!(args->compat813?linux813:native89)(image,size,&ops,space,&info) || !stack89(args,&ops,space,&stack)) goto fail;

    struct user_mode_frame entry;

    if (!user_mode_build_frame(
            info.entry,
            stack,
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
    t->input = args->file!=0;
    t->compat813=args->compat813;
    t->bytes=args->size;
    if(t->compat813){
        struct group9 *g=&groups[t-tasks];
        *g=(struct group9){.out=args->out,.key=args->getkey,.term=args->terminal};
        t->group=g;
        for(unsigned i=0;i<3;i++){
            g->desc[i]=(struct desc9){.refs=1,.kind=i?CON9:IN9};
            t->fd[i]=&g->desc[i];
        }
    }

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

    release9(t);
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

    release9(t);
    ops.destroy(t->space);

    *t = (struct task){0};

    return true;
}

/* The launcher owns one task family. An unreaped child must not retain
 * access to a grant or outlive a cancelled command. */
static void release9(struct task *t)
{
    if(!t->compat813) return;
    for(unsigned i=0;i<FD9;i++) close9(t,i);
    struct task *ch=t->child?find(t->child):0;
    if(ch && ch->parent==t->info.id && active!=ch){
        for(unsigned i=0;i<FD9;i++) close9(ch,i);
        ops.destroy(ch->space);
        *ch=(struct task){0};
    }
    t->child=0;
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
        release9(active);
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
            struct task *root=active->parent?find(active->parent):active;
            activate(0);
            if(root && root->child) release9(root);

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

    if(active->compat813){frame->rax=(uint64_t)-38;return true;}
    switch (frame->rax) {
        case SYS_WRITE:

            frame->rax = (uint64_t)sys_write(
                frame->rdi,
                frame->rsi
            );

            break;

        case SYS_INPUT:
            frame->rax=active->input?INPUT89:0;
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

#include "compat813.inc"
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

    /* SYSCALL with SCE disabled faults at the opcode; never swallow other #UDs. */
    uint8_t op[2];
    if(vector==6 && active->compat813 &&
       ops.read(active->space,frame->rip,op,2) && op[0]==15 && op[1]==5)
        return lx_resume(frame);

    active->info.status =
        -128 - (int64_t)vector;

    return switch_task(frame, true);
}
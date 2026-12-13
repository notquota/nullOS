#include "user_space.h"
#include "../arch/x86_64/exceptions.h"

#define DATA __attribute__((section(".data")))

#define PAGE_PRESENT UINT64_C(1)
#define PAGE_WRITE   UINT64_C(2)
#define PAGE_USER    UINT64_C(4)
#define PAGE_HUGE    UINT64_C(128)

#define PAGE_NX (UINT64_C(1) << 63)

#define PAGE_MASK UINT64_C(0x000ffffffffff000)

#define USER_PML4_SLOT 1u

#define PAGE_SIZE 4096u

struct space {
    uint64_t root;

    bool used;

    uint16_t ds;
    uint16_t es;
    uint16_t fs;
    uint16_t gs;

    unsigned char fx[512]
        __attribute__((aligned(16)));
};

static struct space spaces[USER_TASK_MAX]
    DATA = {0};

static struct user_phys_ops phys
    DATA = {0};

static uint64_t kernel_cr3 DATA = 0;

static struct space *current DATA = 0;

static struct space kernel_state
    DATA = {0};

static void zero(void *pointer, size_t size)
{
    unsigned char *p = pointer;

    while (size--)
        *p++ = 0;
}

static void copy(
    void *destination,
    const void *source,
    size_t size
)
{
    unsigned char *d = destination;

    const unsigned char *s = source;

    while (size--)
        *d++ = *s++;
}

static uint64_t *table(uint64_t physical)
{
    uint64_t *pointer =
        phys.alias(physical & PAGE_MASK);

    if (!pointer)
        kernel_panic("Missing physical page alias");

    return pointer;
}

static bool allocate_page(uint64_t *physical)
{
    if (!phys.alloc(physical))
        return false;

    if (!*physical ||
        (*physical & ~PAGE_MASK) ||
        !phys.alias(*physical)) {

        phys.release(*physical);

        return false;
    }

    zero(
        phys.alias(*physical),
        PAGE_SIZE
    );

    return true;
}

static void destroy_tree(
    uint64_t physical,
    unsigned level
)
{
    uint64_t *entries = table(physical);

    for (unsigned i = 0; i < 512; i++) {
        if (!(entries[i] & PAGE_PRESENT))
            continue;

        uint64_t child =
            entries[i] & PAGE_MASK;

        if (level > 1)
            destroy_tree(child, level - 1);
        else
            phys.release(child);
    }

    phys.release(physical);
}

static void *create_space(void)
{
    for (unsigned i = 0; i < USER_TASK_MAX; i++) {
        struct space *s = &spaces[i];

        if (s->used)
            continue;

        if (!allocate_page(&s->root))
            return 0;

        uint64_t *destination =
            table(s->root);

        uint64_t *source =
            table(kernel_cr3);

        /*
         * Copy existing kernel mappings,
         * removing userspace accessibility
         * at the top level.
         */
        for (unsigned j = 0; j < 512; j++) {
            destination[j] =
                source[j] & ~PAGE_USER;
        }

        /*
         * Dedicated application region.
         */
        destination[USER_PML4_SLOT] = 0;

        /*
         * Initial floating-point environment.
         */
        zero(s->fx, sizeof(s->fx));

        /* x87 control word: 0x037f */
        s->fx[0] = 0x7f;
        s->fx[1] = 0x03;

        /* MXCSR: 0x1f80 */
        s->fx[24] = 0x80;
        s->fx[25] = 0x1f;

        s->ds = 0;
        s->es = 0;
        s->fs = 0;
        s->gs = 0;

        s->used = true;

        return s;
    }

    return 0;
}

static void destroy_space(void *handle)
{
    struct space *s = handle;

    if (!s || !s->used || s == current)
        kernel_panic("Invalid address space destruction");

    uint64_t entry =
        table(s->root)[USER_PML4_SLOT];

    /*
     * Free only privately owned userspace pages.
     * Shared kernel mappings are not destroyed.
     */
    if (entry & PAGE_PRESENT) {
        destroy_tree(
            entry & PAGE_MASK,
            3
        );
    }

    phys.release(s->root);

    zero(s, sizeof(*s));
}

static bool bounds(
    uint64_t address,
    uint64_t length
)
{
    return address >= USER_BASE &&
           address < USER_TOP &&
           length <= USER_TOP - address;
}

static uint64_t *find_leaf(
    struct space *s,
    uint64_t address,
    bool create
)
{
    uint64_t *entries = table(s->root);

    /*
     * Walk PML4, PDPT and PD.
     */
    for (unsigned shift = 39;
         shift >= 21;
         shift -= 9) {

        uint64_t *entry =
            &entries[(address >> shift) & 511];

        if (!(*entry & PAGE_PRESENT)) {
            uint64_t physical;

            if (!create ||
                !allocate_page(&physical)) {

                return 0;
            }

            *entry =
                physical |
                PAGE_PRESENT |
                PAGE_WRITE |
                PAGE_USER;
        }

        if (!(*entry & PAGE_USER) ||
            (*entry & PAGE_HUGE)) {

            return 0;
        }

        entries = table(*entry);
    }

    return &entries[(address >> 12) & 511];
}

static bool map_zero(
    void *handle,
    uint64_t address,
    uint64_t length,
    unsigned permissions
)
{
    struct space *s = handle;

    if (!s ||
        !s->used ||
        s == current ||
        !length ||
        !bounds(address, length) ||
        ((address | length) & 4095) ||
        !(permissions & USER_R) ||
        (permissions & ~7u)) {

        return false;
    }

    /*
     * Enforce W^X:
     *
     * A userspace page cannot be writable
     * and executable simultaneously.
     */
    if ((permissions & (USER_W | USER_X))
        == (USER_W | USER_X)) {

        return false;
    }

    /*
     * Preserve the unmapped stack guard page.
     */
    if (address < USER_STACK_BASE &&
        (address >= USER_IMAGE_END ||
         length > USER_IMAGE_END - address)) {

        return false;
    }

    if (address >= USER_STACK_BASE &&
        permissions != (USER_R | USER_W)) {

        return false;
    }

    for (uint64_t i = 0;
         i < length;
         i += PAGE_SIZE) {

        uint64_t *entry =
            find_leaf(s, address + i, true);

        uint64_t physical;

        if (!entry ||
            (*entry & PAGE_PRESENT) ||
            !allocate_page(&physical)) {

            return false;
        }

        *entry =
            physical |
            PAGE_PRESENT |
            PAGE_USER;

        if (permissions & USER_W)
            *entry |= PAGE_WRITE;

        if (!(permissions & USER_X))
            *entry |= PAGE_NX;
    }

    return true;
}

static bool transfer(
    struct space *s,
    uint64_t address,
    void *buffer,
    size_t size,
    bool to_user, bool live
)
{
    if (!s ||
        !s->used ||
        (to_user && (live != (s == current))) ||
        (!buffer && size) ||
        !bounds(address, size)) {

        return false;
    }

    unsigned char *b = buffer;

    while (size) {
        uint64_t *entry =
            find_leaf(s, address, false);

        if (!entry ||
            (*entry & (PAGE_PRESENT | PAGE_USER))
                != (PAGE_PRESENT | PAGE_USER)) {

            return false;
        }

        if (live && !(*entry & PAGE_WRITE)) return false;
        size_t offset =
            (size_t)(address & 4095);

        size_t count = PAGE_SIZE - offset;

        if (count > size)
            count = size;

        unsigned char *p =
            (unsigned char *)table(*entry)
            + offset;

        /*
         * The ELF loader writes through the
         * supervisor-only physical alias.
         */
        if (to_user)
            copy(p, b, count);
        else
            copy(b, p, count);

        address += count;

        b += count;

        size -= count;
    }

    return true;
}

static bool load(
    void *handle,
    uint64_t address,
    const void *buffer,
    size_t size
)
{
    return transfer(
        handle,
        address,
        (void *)buffer,
        size,
        true, false
    );
}

static bool read_user(
    void *handle,
    uint64_t address,
    void *buffer,
    size_t size
)
{
    return transfer(
        handle,
        address,
        buffer,
        size,
        false, false
    );
}

/* Only the private PML4 slot is copied. No aliasing of writable pages. */
static bool duplicate9(uint64_t from,uint64_t to,unsigned level)
{
    uint64_t *a=table(from),*b=table(to);
    for(unsigned i=0;i<512;i++){
        if(!(a[i]&PAGE_PRESENT)) continue;
        uint64_t pa;
        if(!(a[i]&PAGE_USER) || (a[i]&PAGE_HUGE) || !allocate_page(&pa)) return false;
        b[i]=pa | (a[i] & (PAGE_PRESENT|PAGE_USER|PAGE_WRITE|PAGE_NX));
        if(level==1) copy(table(pa),table(a[i]),PAGE_SIZE);
        else if(!duplicate9(a[i],pa,level-1)) return false;
    }
    return true;
}
static void save_cpu_state(struct space *s);
static void *clone9(void *src)
{
    if(!current || current!=src) return 0;
    struct space *s=create_space();
    if(!s) return 0;
    uint64_t root=table(current->root)[USER_PML4_SLOT],pa;
    if(!(root&PAGE_USER) || !(root&PAGE_PRESENT) || !allocate_page(&pa)){
        destroy_space(s);return 0;
    }
    table(s->root)[USER_PML4_SLOT]=pa|PAGE_USER|PAGE_PRESENT|PAGE_WRITE;
    if(!duplicate9(root,pa,3)){destroy_space(s);return 0;}
    save_cpu_state(s);
    return s;
}

static bool live_write(void *s,uint64_t va,const void *data,size_t n)
{
    return transfer(s,va,(void *)data,n,true,true);
}

static void save_cpu_state(struct space *s)
{
    __asm__ volatile(
        "mov %%ds, %0"
        : "=r"(s->ds)
    );

    __asm__ volatile(
        "mov %%es, %0"
        : "=r"(s->es)
    );

    __asm__ volatile(
        "mov %%fs, %0"
        : "=r"(s->fs)
    );

    __asm__ volatile(
        "mov %%gs, %0"
        : "=r"(s->gs)
    );

    __asm__ volatile(
        "fxsave64 (%0)"
        :
        : "r"(s->fx)
        : "memory"
    );
}

static void restore_cpu_state(
    const struct space *s
)
{
    __asm__ volatile(
        "mov %0, %%ds"
        :
        : "r"(s->ds)
        : "memory"
    );

    __asm__ volatile(
        "mov %0, %%es"
        :
        : "r"(s->es)
        : "memory"
    );

    __asm__ volatile(
        "mov %0, %%fs"
        :
        : "r"(s->fs)
        : "memory"
    );

    __asm__ volatile(
        "mov %0, %%gs"
        :
        : "r"(s->gs)
        : "memory"
    );

    __asm__ volatile(
        "fxrstor64 (%0)"
        :
        : "r"(s->fx)
        : "memory"
    );
}

static void activate(void *handle)
{
    struct space *s = handle;

    if (s == current)
        return;

    if (s && !s->used)
        kernel_panic("Invalid address space");

    struct space *previous =
        current ? current : &kernel_state;

    struct space *next =
        s ? s : &kernel_state;

    save_cpu_state(previous);

    uint64_t cr3 =
        s ? s->root : kernel_cr3;

    /*
     * Activate the next address space.
     */
    __asm__ volatile(
        "mov %0, %%cr3"
        :
        : "r"(cr3)
        : "memory"
    );

    restore_cpu_state(next);

    current = s;
}

static uint64_t read_msr(uint32_t index)
{
    uint32_t low;
    uint32_t high;

    __asm__ volatile(
        "rdmsr"
        : "=a"(low), "=d"(high)
        : "c"(index)
    );

    return ((uint64_t)high << 32) | low;
}

bool user_space_init(
    const struct user_phys_ops *p,
    struct user_backend *out
)
{
    if (!p ||
        !p->alloc ||
        !p->release ||
        !p->alias ||
        !out ||
        kernel_cr3) {

        return false;
    }

    uint64_t cr0;
    uint64_t cr3;
    uint64_t cr4;

    __asm__ volatile(
        "mov %%cr0, %0"
        : "=r"(cr0)
    );

    __asm__ volatile(
        "mov %%cr3, %0"
        : "=r"(cr3)
    );

    __asm__ volatile(
        "mov %%cr4, %0"
        : "=r"(cr4)
    );

    /*
     * Initially support four-level paging
     * and legacy FXSAVE CPU contexts.
     *
     * Reject incompatible CPU configurations.
     */
    if (cr4 & (
        (UINT64_C(1) << 12) |
        (UINT64_C(1) << 16) |
        (UINT64_C(1) << 17) |
        (UINT64_C(1) << 18) |
        (UINT64_C(1) << 21) |
        (UINT64_C(1) << 22) |
        (UINT64_C(1) << 23) |
        (UINT64_C(1) << 24)
    )) {
        return false;
    }

    /*
     * TLS and nonzero FS/GS bases are not
     * supported by this initial runtime.
     */
    if (read_msr(0xc0000100u) ||
        read_msr(0xc0000101u)) {

        return false;
    }

    uint32_t a = 1;
    uint32_t b;
    uint32_t c;
    uint32_t d;

    __asm__ volatile(
        "cpuid"
        : "+a"(a),
          "=b"(b),
          "=c"(c),
          "=d"(d)
    );

    /*
     * Require FXSR, SSE and SSE2.
     */
    uint32_t required =
        (1u << 24) |
        (1u << 25) |
        (1u << 26);

    if ((d & required) != required)
        return false;

    /*
     * Require NX to have already been enabled
     * by the paging manager.
     */
    uint64_t efer = read_msr(0xc0000080u);

    if (!(efer & (UINT64_C(1) << 11)))
        return false;

    uint64_t *root =
        p->alias(cr3 & PAGE_MASK);

    /*
     * Refuse to overwrite existing mappings.
     */
    if (!root || root[USER_PML4_SLOT] != 0)
        return false;

    phys = *p;

    kernel_cr3 = cr3;

    /*
     * Enable floating-point support and
     * supervisor write protection.
     */
    cr0 &= ~(
        (UINT64_C(1) << 2) |
        (UINT64_C(1) << 3)
    );

    cr0 |=
        (UINT64_C(1) << 1) |
        (UINT64_C(1) << 5) |
        (UINT64_C(1) << 16);

    cr4 |=
        (UINT64_C(1) << 9) |
        (UINT64_C(1) << 10);

    __asm__ volatile(
        "mov %0, %%cr0"
        :
        : "r"(cr0)
        : "memory"
    );

    __asm__ volatile(
        "mov %0, %%cr4"
        :
        : "r"(cr4)
        : "memory"
    );

    /* Do not enable opcode emulation if the CPU is using native SYSCALL. */
    if (!(efer & 1)){
        user_set_copyout813(live_write);
        user_set_clone9(clone9);
    }
    *out = (struct user_backend){
        .create = create_space,
        .destroy = destroy_space,
        .map_zero = map_zero,
        .load = load,
        .read = read_user,
        .activate = activate
    };

    return true;
}
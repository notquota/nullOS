#include <stdint.h>
#include <stdbool.h>

#include "drivers/vga.h"
#include "drivers/legacy.h"
#include "drivers/ata.h"

#include "core/log.h"
#include "core/startup.h"

#include "arch/x86_64/tables.h"
#include "arch/x86_64/exceptions.h"
#include "arch/x86_64/user_runtime.h"

#include "mm/pmm.h"
#include "mm/paging.h"
#include "mm/vmm.h"
#include "mm/pageheap.h"
#include "mm/heap.h"

#include "process/process.h"
#include "process/thread.h"
#include "process/scheduler.h"

#include "fs/nullfs.h"
#include "fs/directory.h"
#include "fs/rootfs.h"
#include "fs/recovery.h"

#include "shell/shell.h"
#include "shell/user_bridge.h"


#define DATA __attribute__((section(".data")))


static struct vga_console console DATA = {0};

static uint64_t protected_end DATA = 0;

static struct nullfs_fsck_report
    filesystem_report DATA = {0};


/* Physical memory initialization. */

static bool init_pmm(void)
{
    return pmm_init(
        physmap_boot(),
        protected_end
    );
}


/* Virtual memory initialization. */

static bool init_vmm(void)
{
    return vmm_init(
        vmm_pool_address()
    );
}


/* CPU exception handling. */

static bool init_exceptions(void)
{
    exceptions_install();

    return true;
}


/* Physical memory release adapter. */

static void release_page(uint64_t physical)
{
    if (!pmm_free_page(physical))
        kernel_panic("Invalid physical page release");
}


/* Identity-mapped physical memory adapter. */

static void *physical_alias(uint64_t physical)
{
    if (physical >= PMM_ADDRESS_LIMIT ||
        (physical & 4095)) {

        return 0;
    }

    return (void *)(uintptr_t)physical;
}


/* Userspace console output adapter. */

static void console_char(char character)
{
    vga_putc(&console, character);
}


/* Initialize the complete userspace runtime. */

static bool init_userspace(void)
{
    const struct user_runtime_config config = {

        .physical = {
            .alloc = pmm_alloc_page,

            .release = release_page,

            .alias = physical_alias
        },

        .timer_vector = 0x20,

        .putc = console_char,

        .timer_tick_eoi = timer_tick_eoi
    };

    return user_runtime_init(&config);
}


/* Validate filesystem integrity. */

static bool check_filesystem(void)
{
    return nullfs_fsck(
        false,
        &filesystem_report
    );
}


/* System initialization array. */

static const struct startup_step steps[] = {

    {
        "Initialized Global Descriptor Table.",
        gdt_init
    },

    {
        "Initialized Interrupt Descriptor Table.",
        idt_init
    },

    {
        "Installed CPU exception handlers.",
        init_exceptions
    },

    {
        "Initialized physical memory manager.",
        init_pmm
    },

    {
        "Verified physical page allocation.",
        pmm_self_test
    },

    {
        "Initialized virtual memory manager.",
        init_vmm
    },

    {
        "Verified virtual memory manager.",
        vmm_self_test
    },

    {
        "Initialized active heap paging.",
        paging_init
    },

    {
        "Verified kernel heap.",
        heap_self_test
    },

    {
        "Verified page heap.",
        pageheap_self_test
    },

    {
        "Initialized process manager.",
        process_init
    },

    {
        "Verified process lifecycle.",
        process_self_test
    },

    {
        "Initialized kernel threads.",
        thread_init
    },

    {
        "Verified CPU context switching.",
        thread_self_test
    },

    {
        "Initialized round-robin scheduler.",
        scheduler_init
    },

    {
        "Verified cooperative multitasking.",
        scheduler_self_test
    },

    {
        "Initialized interrupt controller.",
        pic_init
    },

    {
        "Configured PIT timer (100 Hz).",
        timer_init
    },

    {
        "Initialized PS/2 keyboard.",
        keyboard_init
    },

    {
        "Read CMOS real-time clock.",
        rtc_init
    },

    {
        "Detected IDE disk.",
        ata_init
    },

    {
        "Mounted NullFS root filesystem.",
        nullfs_mount
    },

    {
        "Validated NullFS directory tree.",
        nullfs_directory_init
    },

    {
        "Checked filesystem allocation integrity.",
        check_filesystem
    },

    {
        "Initialized system directories.",
        rootfs_init
    },

    {
        "Initialized userspace runtime.",
        init_userspace
    },

    {
        "Installed native demonstration program.",
        user_install_demo
    }
};


/* Main kernel execution. */

_Noreturn void kernel_main(
    uint64_t free_start,
    uint64_t free_end
)
{
    vga_init(&console);

    vga_set_color(
        &console,
        VGA_LIGHT_CYAN,
        VGA_BLACK
    );

    vga_write(
        &console,
        "NullOS Kernel 0.0.1 (x86_64)\n\n"
    );

    /*
     * Verify the bootloader's memory arguments.
     */

    if (free_start >= free_end ||
        free_end > PMM_ADDRESS_LIMIT) {

        kernel_panic("Invalid boot memory range");
    }

    protected_end = free_start;

    /*
     * Run initialization stages.
     */

    startup_run(
        &console,
        steps,
        sizeof(steps) / sizeof(steps[0])
    );

    if (filesystem_report.orphan_blocks) {

        kernel_log(
            &console,
            LOG_WARN,
            "NullFS contains orphaned blocks."
        );
    }

    /*
     * Enable hardware interrupts only after
     * the required subsystems are initialized.
     */

    pic_enable_timer_keyboard();

    __asm__ volatile(
        "sti"
        :
        :
        : "memory"
    );

    /*
     * Start account configuration or login.
     */

    shell_run(&console);
}
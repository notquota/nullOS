#include "user_bridge.h"
#include "user_commands.h"

#include "../arch/x86_64/user_runtime.h"
#include "../mm/pageheap.h"
#include "../fs/directory.h"
#include "../process/elf.h"


extern const unsigned char
    _binary_hello_elf_start[];

extern const unsigned char
    _binary_hello_elf_end[];


static struct vga_console *console
    __attribute__((section(".data"))) = 0;


/* Console adapter. */

static void print(const char *text)
{
    vga_write(console, text);
}


/* Load a native executable from NullFS. */

static bool open_image(
    const char *path,
    const void **data,
    size_t *size
)
{
    struct nullfs_entry entry;

    if (!nullfs_lookup(path, &entry) ||
        entry.type != NULLFS_FILE ||
        !entry.size ||
        entry.size > ELF_IMAGE_MAX) {

        return false;
    }

    void *buffer = kvmalloc(entry.size);

    if (!buffer)
        return false;

    uint32_t bytes;

    if (!nullfs_read_file(
            path,
            buffer,
            entry.size,
            &bytes
        ) ||
        bytes != entry.size) {

        kvfree(buffer);

        return false;
    }

    *data = buffer;

    *size = bytes;

    return true;
}


/* Release the temporary executable buffer. */

static void close_image(const void *data)
{
    kvfree((void *)data);
}


/* Dispatch authenticated process commands. */

bool user_shell_command(
    struct vga_console *c,
    const char *command,
    const char *argument
)
{
    console = c;

    const struct user_command_io io = {
        .print = print,

        .open_image = open_image,

        .close_image = close_image,

        .run_session = user_runtime_run
    };

    const char *argv[] = {
        command,
        argument
    };

    /*
     * commands_execute is reached only after
     * existing root authentication succeeds.
     */

    return user_command(
        &io,
        true,
        *argument ? 2 : 1,
        argv
    );
}


/* Install our demonstration application. */

bool user_install_demo(void)
{
    const char *path = "/bin/hello";

    struct nullfs_entry entry;

    /*
     * Preserve an existing installation.
     */

    if (nullfs_lookup(path, &entry))
        return entry.type == NULLFS_FILE;

    size_t size =
        (uintptr_t)_binary_hello_elf_end -
        (uintptr_t)_binary_hello_elf_start;

    if (!size || size > ELF_IMAGE_MAX)
        return false;

    return nullfs_create_entry(
        path,
        NULLFS_FILE,
        0
    ) &&
    nullfs_write_file(
        path,
        _binary_hello_elf_start,
        (uint32_t)size
    );
}
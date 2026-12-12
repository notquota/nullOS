#ifndef NULLOS_DIRECTORY_H
#define NULLOS_DIRECTORY_H

#include <stdbool.h>
#include <stdint.h>

#define NULLFS_NAME_MAX 48u
#define NULLFS_ROOT_ENTRIES 56u
#define NULLFS_PATH_DEPTH 16u

enum nullfs_entry_type {
    NULLFS_FILE = 1,
    NULLFS_DIRECTORY = 2
};

struct nullfs_entry {
    enum nullfs_entry_type type;

    uint32_t size;
    uint32_t first_block;
    uint32_t created_seconds;

    char name[NULLFS_NAME_MAX + 1];
};

bool nullfs_directory_init(void);

bool nullfs_create_entry(
    const char *path,
    enum nullfs_entry_type type,
    uint32_t created_seconds
);

bool nullfs_lookup(
    const char *path,
    struct nullfs_entry *entry
);

bool nullfs_entry_at(
    uint32_t slot,
    struct nullfs_entry *entry
);

bool nullfs_entry_at_path(
    const char *path,
    uint32_t slot,
    struct nullfs_entry *entry
);

bool nullfs_read_file(
    const char *path,
    void *buffer,
    uint32_t capacity,
    uint32_t *bytes_read
);

bool nullfs_write_file(
    const char *path,
    const void *buffer,
    uint32_t size
);

#endif
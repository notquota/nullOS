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

typedef void (*nullfs_list_fn)(
    const struct nullfs_entry *,
    void *
);

bool nullfs_list_dir(
    const char *,
    nullfs_list_fn,
    void *
);

typedef void (*nullfs_stream_fn)(
    const void *,
    uint32_t,
    void *
);

bool nullfs_stream_file(
    const char *,
    nullfs_stream_fn,
    void *
);

#define NF_META "/.nullfs-attrs"
void nf_load(void);
void nf_forget(uint32_t, unsigned);
bool nf_attr(const char *, unsigned *, unsigned *, bool);
bool nf_move(const char *, const char *);
int nf_slot(uint32_t, unsigned, struct nullfs_entry *);
bool nf_fill_empty(const char *path,uint32_t size,
    bool (*source)(void *,uint32_t,uint8_t *,uint32_t),void *ctx);
#endif
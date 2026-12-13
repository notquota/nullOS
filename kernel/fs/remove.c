#include "remove.h"
#include "directory.h"
#include "nullfs.h"

#include "../drivers/ata.h"

#define ENTRY_SIZE 64u

#define ENTRIES_PER_SECTOR \
    (ATA_SECTOR_SIZE / ENTRY_SIZE)

#define SECTORS_PER_BLOCK \
    (NULLFS_BLOCK_SIZE / ATA_SECTOR_SIZE)

#define PAYLOAD \
    (NULLFS_BLOCK_SIZE - 4u)

#define PATH_CAPACITY \
    (NULLFS_PATH_DEPTH * (NULLFS_NAME_MAX + 1u) + 1u)

/*
 * Decode a little-endian integer.
 */
static uint32_t le32(const uint8_t *p)
{
    return (uint32_t)p[0]
        | ((uint32_t)p[1] << 8)
        | ((uint32_t)p[2] << 16)
        | ((uint32_t)p[3] << 24);
}

/*
 * Resolve the parent of an already validated path.
 */
static bool parent_block(
    const char *path,
    uint32_t *block
)
{
    const char *last = 0;

    for (const char *p = path; *p; ++p) {
        if (*p == '/') {
            last = p;
        }
    }

    char parent[PATH_CAPACITY];

    if (!last || last == path) {
        parent[0] = '/';
        parent[1] = 0;
    } else {
        unsigned length = (unsigned)(last - path);

        if (length >= sizeof(parent)) {
            return false;
        }

        for (unsigned i = 0; i < length; ++i) {
            parent[i] = path[i];
        }

        parent[length] = 0;
    }

    struct nullfs_entry entry;

    if (!nullfs_lookup(parent, &entry)
        || entry.type != NULLFS_DIRECTORY) {
        return false;
    }

    *block = entry.first_block;

    return true;
}

/*
 * Verify that a raw directory entry matches
 * the requested filesystem entry.
 */
static bool matches(
    const uint8_t *raw,
    const struct nullfs_entry *entry
)
{
    if (raw[0] != entry->type
        || !raw[1]
        || raw[1] > NULLFS_NAME_MAX
        || le32(raw + 4) != entry->size
        || le32(raw + 8) != entry->first_block
        || le32(raw + 12) != entry->created_seconds) {
        return false;
    }

    unsigned length = 0;

    while (entry->name[length]) {
        ++length;
    }

    if (raw[1] != length) {
        return false;
    }

    for (unsigned i = 0; i < length; ++i) {
        if (raw[16 + i] != (uint8_t)entry->name[i]) {
            return false;
        }
    }

    return true;
}

/*
 * Remove the entry from its parent directory.
 */
static bool clear_entry(
    uint32_t dir,
    const struct nullfs_entry *entry
)
{
    uint8_t sector[ATA_SECTOR_SIZE];

    uint32_t start =
        ATA_FS_START
        + dir * SECTORS_PER_BLOCK
        + 1;

    for (uint32_t i = 0;
         i < SECTORS_PER_BLOCK - 1;
         ++i) {

        if (!ata_read_sector(start + i, sector)) {
            return false;
        }

        for (unsigned slot = 0;
             slot < ENTRIES_PER_SECTOR;
             ++slot) {

            uint8_t *raw =
                sector + slot * ENTRY_SIZE;

            if (!matches(raw, entry)) {
                continue;
            }

            // Clear the directory metadata.
            for (unsigned j = 0; j < ENTRY_SIZE; ++j) {
                raw[j] = 0;
            }

            if (!ata_write_sector(start + i, sector)) {
                nullfs_directory_init();

                return false;
            }

            nf_forget(dir,i*ENTRIES_PER_SECTOR+slot);
            return true;
        }
    }

    return false;
}

/*
 * Check whether a directory contains any entries.
 */
static bool directory_empty(uint32_t block)
{
    uint8_t data[NULLFS_BLOCK_SIZE];

    if (!nullfs_read_block(block, data)) {
        return false;
    }

    /*
     * The first sector contains the directory header.
     * All remaining sectors contain directory entries.
     */
    for (unsigned i = ATA_SECTOR_SIZE;
         i < sizeof(data);
         ++i) {

        if (data[i]) {
            return false;
        }
    }

    return true;
}

/*
 * Release every block belonging to a file.
 */
static bool release_file(
    uint32_t block,
    uint32_t size
)
{
    uint8_t data[NULLFS_BLOCK_SIZE];

    while (size) {
        if (!nullfs_read_block(block, data)) {
            return false;
        }

        uint32_t next = le32(data);

        if (!nullfs_free_block(block)) {
            return false;
        }

        size -= size < PAYLOAD
            ? size
            : PAYLOAD;

        block = next;
    }

    return block == 0;
}

/*
 * Remove a filesystem entry.
 */
static bool remove_entry(
    const char *path,
    enum nullfs_entry_type type
)
{
    if (!path
        || !*path
        || !nullfs_directory_init()) {
        return false;
    }

    struct nullfs_entry entry;

    if (!nullfs_lookup(path, &entry)
        || entry.type != type
        || entry.name[0] == '/') {
        return false;
    }

    uint32_t dir;

    if (!parent_block(path, &dir)) {
        return false;
    }

    if (type == NULLFS_DIRECTORY
        && !directory_empty(entry.first_block)) {
        return false;
    }

    /*
     * Persist the removal before releasing
     * any referenced storage blocks.
     */
    if (!clear_entry(dir, &entry)) {
        return false;
    }

    if (type == NULLFS_DIRECTORY) {
        return nullfs_free_block(entry.first_block);
    }

    return release_file(
        entry.first_block,
        entry.size
    );
}

bool nullfs_unlink(const char *path)
{
    return remove_entry(
        path,
        NULLFS_FILE
    );
}

bool nullfs_rmdir(const char *path)
{
    return remove_entry(
        path,
        NULLFS_DIRECTORY
    );
}
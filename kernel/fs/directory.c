#include "directory.h"
#include "nullfs.h"
#include "../drivers/ata.h"

#define ENTRY_SIZE 64u

#define ENTRIES_PER_SECTOR \
    (ATA_SECTOR_SIZE / ENTRY_SIZE)

#define SECTORS_PER_BLOCK \
    (NULLFS_BLOCK_SIZE / ATA_SECTOR_SIZE)

#define PAYLOAD (NULLFS_BLOCK_SIZE - 4u)

#define MAX_BLOCKS \
    (ATA_MAX_SECTORS / SECTORS_PER_BLOCK)

static uint8_t claimed[MAX_BLOCKS / 8]
    __attribute__((section(".data"))) = {0};

static uint32_t root
    __attribute__((section(".data"))) = 0;

static bool ready
    __attribute__((section(".data"))) = false;

static uint32_t le32(const uint8_t *p)
{
    return (uint32_t)p[0]
        | ((uint32_t)p[1] << 8)
        | ((uint32_t)p[2] << 16)
        | ((uint32_t)p[3] << 24);
}

static void store32(uint8_t *p, uint32_t value)
{
    for (unsigned i = 0; i < 4; ++i) {
        p[i] = (uint8_t)(value >> (8 * i));
    }
}

static bool equal(const char *a, const char *b)
{
    while (*a && *a == *b) {
        ++a;
        ++b;
    }

    return *a == *b;
}

static bool valid_name(const char *name)
{
    unsigned length = 0;

    while (name[length]) {
        unsigned char c = name[length++];

        if (length > NULLFS_NAME_MAX
            || c < 32
            || c > 126
            || c == '/') {
            return false;
        }
    }

    return length
        && !equal(name, ".")
        && !equal(name, "..");
}

static uint32_t slot_lba(
    uint32_t dir,
    uint32_t slot
)
{
    return ATA_FS_START
        + dir * SECTORS_PER_BLOCK
        + 1
        + slot / ENTRIES_PER_SECTOR;
}

static bool read_slot(
    uint32_t dir,
    uint32_t slot,
    uint8_t *raw
)
{
    uint8_t sector[ATA_SECTOR_SIZE];

    if (!ata_read_sector(
        slot_lba(dir, slot),
        sector
    )) {
        return false;
    }

    unsigned offset =
        (slot % ENTRIES_PER_SECTOR)
        * ENTRY_SIZE;

    for (unsigned i = 0; i < ENTRY_SIZE; ++i) {
        raw[i] = sector[offset + i];
    }

    return true;
}

static bool commit(
    uint32_t dir,
    uint32_t slot,
    const uint8_t *raw
)
{
    uint8_t sector[ATA_SECTOR_SIZE];

    uint32_t lba = slot_lba(dir, slot);

    if (!ata_read_sector(lba, sector)) {
        ready = false;
        return false;
    }

    unsigned offset =
        (slot % ENTRIES_PER_SECTOR)
        * ENTRY_SIZE;

    for (unsigned i = 0; i < ENTRY_SIZE; ++i) {
        sector[offset + i] = raw[i];
    }

    if (!ata_write_sector(lba, sector)) {
        ready = false;
        return false;
    }

    return true;
}

static void decode(
    const uint8_t *raw,
    struct nullfs_entry *entry
)
{
    entry->type = (enum nullfs_entry_type)raw[0];

    entry->size = le32(raw + 4);
    entry->first_block = le32(raw + 8);
    entry->created_seconds = le32(raw + 12);

    for (unsigned i = 0; i < raw[1]; ++i) {
        entry->name[i] = (char)raw[16 + i];
    }

    entry->name[raw[1]] = 0;
}

static bool claim(uint32_t block)
{
    if (!block || block >= MAX_BLOCKS) {
        return false;
    }

    uint8_t mask = 1u << (block % 8);

    if (claimed[block / 8] & mask) {
        return false;
    }

    claimed[block / 8] |= mask;

    return true;
}

static bool valid_chain(
    uint32_t block,
    uint32_t size
)
{
    uint8_t data[NULLFS_BLOCK_SIZE];

    while (size) {
        if (!claim(block)
            || !nullfs_read_block(block, data)) {
            return false;
        }

        block = le32(data);

        size -= size < PAYLOAD
            ? size
            : PAYLOAD;
    }

    return !block;
}

static bool valid_child(uint32_t block)
{
    uint8_t data[NULLFS_BLOCK_SIZE];

    if (!claim(block)
        || !nullfs_read_block(block, data)) {
        return false;
    }

    const char *magic = "NFSDIR01";

    for (unsigned i = 0; i < 8; ++i) {
        if (data[i] != (uint8_t)magic[i]) {
            return false;
        }
    }

    if (le32(data + 8) != NULLFS_VERSION) {
        return false;
    }

    for (unsigned i = 12;
         i < ATA_SECTOR_SIZE;
         ++i) {

        if (data[i]) {
            return false;
        }
    }

    return true;
}

static bool valid_raw(const uint8_t *raw)
{
    if (!raw[0]) {
        for (unsigned i = 1; i < ENTRY_SIZE; ++i) {
            if (raw[i]) {
                return false;
            }
        }

        return true;
    }

    if ((raw[0] != NULLFS_FILE
         && raw[0] != NULLFS_DIRECTORY)
        || !raw[1]
        || raw[1] > NULLFS_NAME_MAX
        || raw[2]
        || raw[3]
        || le32(raw + 12) >= 86400) {

        return false;
    }

    struct nullfs_entry entry;

    decode(raw, &entry);

    if (!valid_name(entry.name)) {
        return false;
    }

    for (unsigned i = 0; i < raw[1]; ++i) {
        if (!raw[16 + i]) {
            return false;
        }
    }

    for (unsigned i = 16 + raw[1];
         i < ENTRY_SIZE;
         ++i) {

        if (raw[i]) {
            return false;
        }
    }

    return true;
}

/*
 * Validate the entire reachable directory tree.
 */
bool nullfs_directory_init(void)
{
    struct nullfs_volume volume;

    ready = false;

    if (!nullfs_get_volume(&volume)) {
        return false;
    }

    root = volume.root_block;

    for (unsigned i = 0; i < sizeof(claimed); ++i) {
        claimed[i] = 0;
    }

    uint32_t dirs[NULLFS_PATH_DEPTH + 1] = {root};
    uint32_t slots[NULLFS_PATH_DEPTH + 1] = {0};

    unsigned depth = 0;

    uint8_t raw[ENTRY_SIZE];
    uint8_t previous[ENTRY_SIZE];

    for (;;) {
        if (slots[depth] == NULLFS_ROOT_ENTRIES) {
            if (!depth) {
                break;
            }

            --depth;
            continue;
        }

        uint32_t slot = slots[depth]++;

        if (!read_slot(dirs[depth], slot, raw)
            || !valid_raw(raw)) {
            return false;
        }

        if (!raw[0]) {
            continue;
        }

        if (depth == NULLFS_PATH_DEPTH) {
            return false;
        }

        struct nullfs_entry entry;

        decode(raw, &entry);

        // Reject duplicate names in this directory.
        for (uint32_t i = 0; i < slot; ++i) {
            if (!read_slot(
                dirs[depth],
                i,
                previous
            )) {
                return false;
            }

            if (previous[0]
                && previous[1] == raw[1]) {

                unsigned j = 0;

                while (j < raw[1]
                    && previous[16 + j] == raw[16 + j]) {
                    ++j;
                }

                if (j == raw[1]) {
                    return false;
                }
            }
        }

        if (entry.type == NULLFS_FILE) {
            if (!valid_chain(
                entry.first_block,
                entry.size
            )) {
                return false;
            }
        } else {
            if (entry.size
                || !valid_child(entry.first_block)) {
                return false;
            }

            ++depth;

            dirs[depth] = entry.first_block;
            slots[depth] = 0;
        }
    }

    ready = true;

    return true;
}

static bool available(void)
{
    struct nullfs_volume volume;

    return ready && nullfs_get_volume(&volume);
}

/*
 * Search a directory for a name and its first free slot.
 */
static bool search(
    uint32_t dir,
    const char *name,
    uint32_t *found,
    uint32_t *empty,
    uint8_t *raw
)
{
    *found = NULLFS_ROOT_ENTRIES;
    *empty = NULLFS_ROOT_ENTRIES;

    for (uint32_t i = 0;
         i < NULLFS_ROOT_ENTRIES;
         ++i) {

        if (!read_slot(dir, i, raw)
            || !valid_raw(raw)) {
            return false;
        }

        if (!raw[0]) {
            if (*empty == NULLFS_ROOT_ENTRIES) {
                *empty = i;
            }
        } else {
            struct nullfs_entry entry;

            decode(raw, &entry);

            if (equal(entry.name, name)) {
                *found = i;

                return true;
            }
        }
    }

    return true;
}

/*
 * Resolve a path to its parent directory and final name.
 */
static bool parent(
    const char *path,
    uint32_t *dir,
    char name[NULLFS_NAME_MAX + 1]
)
{
    if (!available() || !path) {
        return false;
    }

    *dir = root;

    if (*path == '/') {
        ++path;
    }

    for (unsigned depth = 0;
         depth < NULLFS_PATH_DEPTH;
         ++depth) {

        unsigned length = 0;

        while (*path && *path != '/') {
            if (length == NULLFS_NAME_MAX) {
                return false;
            }

            name[length++] = *path++;
        }

        name[length] = 0;

        if (!valid_name(name)) {
            return false;
        }

        if (!*path) {
            return true;
        }

        uint32_t found;
        uint32_t empty;

        uint8_t raw[ENTRY_SIZE];

        if (!search(
                *dir,
                name,
                &found,
                &empty,
                raw
            )
            || found == NULLFS_ROOT_ENTRIES
            || raw[0] != NULLFS_DIRECTORY) {

            return false;
        }

        *dir = le32(raw + 8);

        ++path;
    }

    return false;
}

bool nullfs_lookup(
    const char *path,
    struct nullfs_entry *entry
)
{
    if (!entry || !path || !available()) {
        return false;
    }

    if (equal(path, "/")) {
        *entry = (struct nullfs_entry) {
            .type = NULLFS_DIRECTORY,
            .first_block = root,
            .name = "/"
        };

        return true;
    }

    uint32_t dir;
    uint32_t found;
    uint32_t empty;

    char name[NULLFS_NAME_MAX + 1];

    uint8_t raw[ENTRY_SIZE];

    if (!parent(path, &dir, name)
        || !search(dir, name, &found, &empty, raw)
        || found == NULLFS_ROOT_ENTRIES) {
        return false;
    }

    decode(raw, entry);

    return true;
}

bool nullfs_entry_at_path(
    const char *path,
    uint32_t slot,
    struct nullfs_entry *entry
)
{
    if (!available()
        || !path
        || !entry
        || slot >= NULLFS_ROOT_ENTRIES) {
        return false;
    }

    uint32_t dir = root;

    if (!equal(path, "/")) {
        struct nullfs_entry child;

        if (!nullfs_lookup(path, &child)
            || child.type != NULLFS_DIRECTORY) {
            return false;
        }

        dir = child.first_block;
    }

    uint8_t raw[ENTRY_SIZE];

    if (!read_slot(dir, slot, raw)
        || !valid_raw(raw)
        || !raw[0]) {
        return false;
    }

    decode(raw, entry);

    return true;
}

bool nullfs_entry_at(
    uint32_t slot,
    struct nullfs_entry *entry
)
{
    return nullfs_entry_at_path("/", slot, entry);
}

bool nullfs_create_entry(
    const char *path,
    enum nullfs_entry_type type,
    uint32_t created_seconds
)
{
    uint32_t dir;
    uint32_t found;
    uint32_t empty;
    uint32_t block = 0;

    char name[NULLFS_NAME_MAX + 1];

    uint8_t raw[ENTRY_SIZE];

    if ((type != NULLFS_FILE
         && type != NULLFS_DIRECTORY)
        || created_seconds >= 86400
        || !parent(path, &dir, name)
        || !search(dir, name, &found, &empty, raw)
        || found != NULLFS_ROOT_ENTRIES
        || empty == NULLFS_ROOT_ENTRIES) {
        return false;
    }

    if (type == NULLFS_DIRECTORY) {
        uint8_t data[NULLFS_BLOCK_SIZE];

        if (!nullfs_alloc_block(&block)) {
            return false;
        }

        for (unsigned i = 0; i < sizeof(data); ++i) {
            data[i] = 0;
        }

        const char *magic = "NFSDIR01";

        for (unsigned i = 0; i < 8; ++i) {
            data[i] = (uint8_t)magic[i];
        }

        store32(data + 8, NULLFS_VERSION);

        if (!nullfs_write_block(block, data)) {
            if (!nullfs_free_block(block)) {
                ready = false;
            }

            return false;
        }
    }

    for (unsigned i = 0; i < ENTRY_SIZE; ++i) {
        raw[i] = 0;
    }

    raw[0] = (uint8_t)type;

    while (name[raw[1]]) {
        raw[16 + raw[1]] = (uint8_t)name[raw[1]];

        ++raw[1];
    }

    store32(raw + 8, block);
    store32(raw + 12, created_seconds);

    return commit(dir, empty, raw);
}

bool nullfs_read_file(
    const char *path,
    void *buffer,
    uint32_t capacity,
    uint32_t *bytes_read
)
{
    if (!bytes_read) {
        return false;
    }

    *bytes_read = 0;

    struct nullfs_entry entry;

    if (!nullfs_lookup(path, &entry)
        || entry.type != NULLFS_FILE
        || entry.size > capacity
        || (entry.size && !buffer)) {
        return false;
    }

    uint8_t data[NULLFS_BLOCK_SIZE];

    uint8_t *output = buffer;

    uint32_t left = entry.size;
    uint32_t block = entry.first_block;

    while (left) {
        if (!nullfs_read_block(block, data)) {
            return false;
        }

        uint32_t count =
            left < PAYLOAD
                ? left
                : PAYLOAD;

        for (uint32_t i = 0; i < count; ++i) {
            *output++ = data[4 + i];
        }

        left -= count;

        block = le32(data);
    }

    if (block) {
        return false;
    }

    *bytes_read = entry.size;

    return true;
}

static bool release(uint32_t block)
{
    uint8_t data[NULLFS_BLOCK_SIZE];

    while (block) {
        if (!nullfs_read_block(block, data)
            || !nullfs_free_block(block)) {

            ready = false;

            return false;
        }

        block = le32(data);
    }

    return true;
}

bool nullfs_write_file(
    const char *path,
    const void *buffer,
    uint32_t size
)
{
    uint32_t dir;
    uint32_t found;
    uint32_t empty;
    uint32_t free_count;

    char name[NULLFS_NAME_MAX + 1];

    uint8_t raw[ENTRY_SIZE];

    uint32_t needed =
        size / PAYLOAD
        + (size % PAYLOAD != 0);

    if ((size && !buffer)
        || !parent(path, &dir, name)
        || !search(dir, name, &found, &empty, raw)
        || found == NULLFS_ROOT_ENTRIES
        || raw[0] != NULLFS_FILE
        || !nullfs_free_count(&free_count)
        || needed > free_count) {
        return false;
    }

    uint32_t old = le32(raw + 8);
    uint32_t head = 0;

    uint8_t data[NULLFS_BLOCK_SIZE];

    const uint8_t *input = buffer;

    for (uint32_t end = size; end;) {
        uint32_t offset =
            ((end - 1) / PAYLOAD) * PAYLOAD;

        uint32_t block;

        if (!nullfs_alloc_block(&block)) {
            release(head);

            return false;
        }

        for (unsigned i = 0; i < sizeof(data); ++i) {
            data[i] = 0;
        }

        store32(data, head);

        for (uint32_t i = 0;
             i < end - offset;
             ++i) {

            data[4 + i] = input[offset + i];
        }

        if (!nullfs_write_block(block, data)) {
            if (!nullfs_free_block(block)) {
                ready = false;
            }

            release(head);

            return false;
        }

        head = block;
        end = offset;
    }

    store32(raw + 4, size);
    store32(raw + 8, head);

    if (!commit(dir, found, raw)) {
        return false;
    }

    return release(old);
}
bool nullfs_list_dir(
    const char *path,
    nullfs_list_fn emit,
    void *context
)
{
    struct nullfs_entry dir;
    struct nullfs_entry entry;

    uint8_t raw[ENTRY_SIZE];

    if (!emit ||
        !nullfs_lookup(path, &dir) ||
        dir.type != NULLFS_DIRECTORY) {
        return false;
    }

    for (uint32_t i = 0;
         i < NULLFS_ROOT_ENTRIES;
         ++i) {

        if (!read_slot(dir.first_block, i, raw) ||
            !valid_raw(raw)) {
            return false;
        }

        if (raw[0]) {
            decode(raw, &entry);
            emit(&entry, context);
        }
    }

    return true;
}

bool nullfs_stream_file(
    const char *path,
    nullfs_stream_fn emit,
    void *context
)
{
    struct nullfs_entry entry;
    uint8_t data[NULLFS_BLOCK_SIZE];

    if (!emit ||
        !nullfs_lookup(path, &entry) ||
        entry.type != NULLFS_FILE) {
        return false;
    }

    uint32_t remaining = entry.size;
    uint32_t block = entry.first_block;

    while (remaining) {
        if (!block ||
            !nullfs_read_block(block, data)) {
            return false;
        }

        uint32_t count =
            remaining < PAYLOAD
                ? remaining
                : PAYLOAD;

        emit(data + 4, count, context);

        remaining -= count;
        block = le32(data);
    }

    return block == 0;
}

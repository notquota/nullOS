#include "directory.h"
#include "remove.h"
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


/* One optional record per customized (directory block, slot). */
struct nf_record { uint32_t dir, slot, mode, uid; };
static struct {
    uint32_t magic, version;
    struct nf_record rows[240];
} meta __attribute__((section(".data"))) = {0};

static bool nf_read_attrs(void)
{
    struct nullfs_entry e;
    uint32_t n;
    meta.magic=0x3141464eu;
    meta.version=1;
    for (unsigned i=0;i<240;i++) meta.rows[i]=(struct nf_record){0};
    bool exists=false;
    for (unsigned k=0;k<NULLFS_ROOT_ENTRIES;k++) {
        int rc=nf_slot(root,k,&e);
        if (rc<0) return false;
        if (rc && equal(e.name,".nullfs-attrs")) { exists=true; break; }
    }
    if (!exists) return true;
    if (e.type!=NULLFS_FILE || e.size!=sizeof meta ||
        !nullfs_read_file(NF_META,&meta,sizeof meta,&n) ||
        n!=sizeof meta || meta.magic!=0x3141464eu || meta.version!=1)
        return false;
    for (unsigned i=0;i<240;i++)
        if (meta.rows[i].mode>0777 || meta.rows[i].slot>=NULLFS_ROOT_ENTRIES)
            return false;
    return true;
}

static bool attrs_ok __attribute__((section(".data")))=false;

void nf_load(void)
{
    attrs_ok=nf_read_attrs();
    if (!attrs_ok)
        for (unsigned i=0;i<240;i++) meta.rows[i]=(struct nf_record){0};
}

static bool nf_save(void)
{
    struct nullfs_entry e;
    bool fresh=!nullfs_lookup(NF_META,&e);
    if (fresh && !nullfs_create_entry(NF_META,NULLFS_FILE,0)) return false;
    if (nullfs_write_file(NF_META,&meta,sizeof meta)) return true;
    if (fresh) (void)nullfs_unlink(NF_META);
    return false;
}

static int nf_index(uint32_t dir, unsigned slot)
{
    for (unsigned i=0;i<240;i++)
        if (meta.rows[i].dir==dir && meta.rows[i].slot==slot)
            return (int)i;
    return -1;
}

static bool nf_change(int i, struct nf_record r)
{
    if (!attrs_ok || i<0) return false;
    struct nf_record old=meta.rows[i];
    meta.rows[i]=r;
    if (nf_save()) return true;
    meta.rows[i]=old;
    return false;
}

void nf_forget(uint32_t dir, unsigned slot)
{
    int i=nf_index(dir,slot);
    if (i>=0) (void)nf_change(i,(struct nf_record){0});
}

bool nf_attr(const char *path, unsigned *mode, unsigned *uid, bool set)
{
    uint32_t dir,slot,empty;
    char name[NULLFS_NAME_MAX+1];
    uint8_t raw[ENTRY_SIZE];
    if (!attrs_ok) return false;
    if (equal(path,"/")) {
        if (set) return false;
        *mode=0755; *uid=0; return true;
    }
    if (equal(path,NF_META) || !parent(path,&dir,name) ||
        !search(dir,name,&slot,&empty,raw) || slot==NULLFS_ROOT_ENTRIES)
        return false;
    int i=nf_index(dir,slot);
    unsigned base=raw[0]==NULLFS_DIRECTORY?0755:0644;
    if (equal(path,"/root")) base=0700;
    if (equal(path,"/root/.account")) base=0600;
    if (!set) {
        *mode=i<0?base:meta.rows[i].mode;
        *uid=i<0?0:meta.rows[i].uid;
        return true;
    }
    if (*mode>0777) return false;
    if (*mode==base && !*uid)
        return i<0 || nf_change(i,(struct nf_record){0});
    if (i<0)
        for (unsigned j=0;j<240;j++)
            if (!meta.rows[j].dir) {i=(int)j;break;}
    return nf_change(i,(struct nf_record){dir,slot,*mode,*uid});
}

int nf_slot(uint32_t dir,unsigned slot,struct nullfs_entry *e)
{
    uint8_t raw[ENTRY_SIZE];
    if (!available() || slot>=NULLFS_ROOT_ENTRIES ||
        !read_slot(dir,slot,raw) || !valid_raw(raw)) return -1;
    if (!raw[0]) return 0;
    decode(raw,e);
    return 1;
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

    int stale=nf_index(dir,empty);
    if (stale>=0 && !equal(path,NF_META) &&
        !nf_change(stale,(struct nf_record){0})) return false;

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


bool nf_move(const char *src,const char *dst)
{
    uint32_t a,b,i,j,free_slot;
    uint8_t raw[ENTRY_SIZE],other[ENTRY_SIZE];
    char x[NULLFS_NAME_MAX+1],y[NULLFS_NAME_MAX+1];
    if (!parent(src,&a,x) || !parent(dst,&b,y) ||
        !search(a,x,&i,&free_slot,raw) || i==NULLFS_ROOT_ENTRIES ||
        !search(b,y,&j,&free_slot,other) || j!=NULLFS_ROOT_ENTRIES)
        return false;
    if (a==b) {
        raw[1]=0;
        for (unsigned k=16;k<ENTRY_SIZE;k++) raw[k]=0;
        while (y[raw[1]]) {
            raw[16+raw[1]]=(uint8_t)y[raw[1]];
            ++raw[1];
        }
        return commit(a,i,raw);
    }
    if (raw[0]!=NULLFS_FILE) return false;
    static uint8_t tmp[65536] __attribute__((section(".data")))={0};
    uint32_t n;
    unsigned mode,uid;
    if (!nf_attr(src,&mode,&uid,false) ||
        !nullfs_read_file(src,tmp,sizeof tmp,&n) ||
        !nullfs_create_entry(dst,NULLFS_FILE,le32(raw+12))) return false;
    if (!nullfs_write_file(dst,tmp,n) || !nf_attr(dst,&mode,&uid,true)) {
        (void)nullfs_unlink(dst);
        return false;
    }
    /* Re-read each byte of the new file before removing the old name. */
    struct nullfs_entry check;
    uint8_t data[NULLFS_BLOCK_SIZE];
    if (!nullfs_lookup(dst,&check) || check.size!=n) return false;
    uint32_t block=check.first_block;
    for (uint32_t pos=0;pos<n;) {
        if (!block || !nullfs_read_block(block,data)) return false;
        for (unsigned k=4;k<sizeof data && pos<n;k++)
            if (data[k]!=tmp[pos++]) return false;
        block=le32(data);
    }
    if (block) return false;
    return nullfs_unlink(src);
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

/* Staged input, in reverse 4092-byte block order. */
bool nf_fill_empty(const char *path,uint32_t size,
    bool (*source)(void *,uint32_t,uint8_t *,uint32_t),void *ctx)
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

    if (!source
        || !parent(path, &dir, name)
        || !search(dir, name, &found, &empty, raw)
        || found == NULLFS_ROOT_ENTRIES
        || raw[0] != NULLFS_FILE || le32(raw+4) || le32(raw+8)
        || !nullfs_free_count(&free_count)
        || needed > free_count) {
        return false;
    }

    uint32_t old = le32(raw + 8);
    uint32_t head = 0;

    uint8_t data[NULLFS_BLOCK_SIZE];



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

        if (!source(ctx,offset,data+4,end-offset)) {
            if (!nullfs_free_block(block)) ready=false;
            release(head);
            return false;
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

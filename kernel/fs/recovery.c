#include "recovery.h"
#include "directory.h"
#include "nullfs.h"

#include "../drivers/ata.h"

#define SECTORS_PER_BLOCK \
    (NULLFS_BLOCK_SIZE / ATA_SECTOR_SIZE)

#define BITS_PER_SECTOR \
    (ATA_SECTOR_SIZE * 8u)

#define ENTRY_SIZE 64u

#define ENTRIES_PER_SECTOR \
    (ATA_SECTOR_SIZE / ENTRY_SIZE)

#define FILE_PAYLOAD \
    (NULLFS_BLOCK_SIZE - 4u)

#define MAX_BLOCKS \
    (ATA_MAX_SECTORS / SECTORS_PER_BLOCK)

static uint8_t reachable[MAX_BLOCKS / 8]
    __attribute__((section(".data"))) = {0};

/*
 * Read a little-endian integer.
 */
static uint32_t le32(const uint8_t *p)
{
    return (uint32_t)p[0]
        | ((uint32_t)p[1] << 8)
        | ((uint32_t)p[2] << 16)
        | ((uint32_t)p[3] << 24);
}

/*
 * Check whether a block has been referenced.
 */
static bool referenced(uint32_t block)
{
    return (reachable[block / 8]
        & (1u << (block % 8))) != 0;
}

/*
 * Mark an allocated block as reachable.
 */
static bool mark(
    const struct nullfs_volume *volume,
    uint32_t block
)
{
    if (block < volume->first_data_block
        || block >= volume->blocks
        || referenced(block)) {
        return false;
    }

    reachable[block / 8] |= 1u << (block % 8);

    return true;
}

/*
 * Walk a file's allocated block chain.
 */
static bool mark_file(
    const struct nullfs_volume *volume,
    uint32_t block,
    uint32_t size
)
{
    uint8_t data[NULLFS_BLOCK_SIZE];

    while (size) {
        if (!mark(volume, block)
            || !nullfs_read_block(block, data)) {
            return false;
        }

        block = le32(data);

        size -= size < FILE_PAYLOAD
            ? size
            : FILE_PAYLOAD;
    }

    return block == 0;
}

/*
 * Collect all reachable directory and file blocks.
 */
static bool collect(
    const struct nullfs_volume *volume
)
{
    uint32_t dirs[NULLFS_PATH_DEPTH + 1] = {
        volume->root_block
    };

    uint32_t slots[NULLFS_PATH_DEPTH + 1] = {0};

    unsigned depth = 0;

    uint8_t sector[ATA_SECTOR_SIZE];

    for (;;) {
        if (slots[depth] == NULLFS_ROOT_ENTRIES) {
            if (!depth) {
                return true;
            }

            --depth;

            continue;
        }

        uint32_t slot = slots[depth]++;

        uint32_t lba =
            ATA_FS_START
            + dirs[depth] * SECTORS_PER_BLOCK
            + 1
            + slot / ENTRIES_PER_SECTOR;

        if (!ata_read_sector(lba, sector)) {
            return false;
        }

        const uint8_t *raw =
            sector
            + (slot % ENTRIES_PER_SECTOR)
            * ENTRY_SIZE;

        if (!raw[0]) {
            continue;
        }

        uint32_t block = le32(raw + 8);
        uint32_t size = le32(raw + 4);

        if (raw[0] == NULLFS_FILE) {
            if (!mark_file(volume, block, size)) {
                return false;
            }

        } else if (raw[0] == NULLFS_DIRECTORY) {
            if (size
                || depth == NULLFS_PATH_DEPTH
                || !mark(volume, block)) {
                return false;
            }

            ++depth;

            dirs[depth] = block;
            slots[depth] = 0;

        } else {
            return false;
        }
    }
}

/*
 * Compare the allocation bitmap against reachable blocks.
 */
static bool scan_bitmap(
    const struct nullfs_volume *volume,
    bool repair,
    struct nullfs_fsck_report *report
)
{
    uint8_t sector[ATA_SECTOR_SIZE];

    uint32_t start =
        ATA_FS_START
        + volume->bitmap_start * SECTORS_PER_BLOCK;

    uint32_t count =
        volume->bitmap_blocks * SECTORS_PER_BLOCK;

    for (uint32_t i = 0; i < count; ++i) {
        if (!ata_read_sector(start + i, sector)) {
            return false;
        }

        for (uint32_t bit = 0;
             bit < BITS_PER_SECTOR;
             ++bit) {

            uint32_t block =
                i * BITS_PER_SECTOR + bit;

            bool used =
                (sector[bit / 8]
                & (1u << (bit % 8))) != 0;

            /*
             * Reserved metadata and nonexistent blocks
             * must remain marked unavailable.
             */
            if (block < volume->first_data_block
                || block >= volume->blocks) {

                if (!used) {
                    return false;
                }

                continue;
            }

            if (referenced(block)) {
                if (!used) {
                    return false;
                }

                if (!repair) {
                    ++report->referenced_blocks;
                }

            } else if (used) {
                if (repair) {
                    if (!nullfs_free_block(block)) {
                        return false;
                    }

                    ++report->reclaimed_blocks;

                } else {
                    ++report->orphan_blocks;
                }

            } else if (!repair) {
                ++report->free_blocks;
            }
        }
    }

    return true;
}

/*
 * NullFS integrity checker.
 *
 * repair = false: audit only.
 * repair = true: reclaim unreferenced allocated blocks.
 */
bool nullfs_fsck(
    bool repair,
    struct nullfs_fsck_report *report
)
{
    if (!report) {
        return false;
    }

    *report = (struct nullfs_fsck_report){0};

    struct nullfs_volume volume;

    if (!nullfs_get_volume(&volume)
        || !volume.blocks
        || volume.blocks > MAX_BLOCKS
        || !nullfs_directory_init()) {
        return false;
    }

    for (unsigned i = 0;
         i < sizeof(reachable);
         ++i) {

        reachable[i] = 0;
    }

    /*
     * Complete validation before attempting recovery.
     */
    if (!collect(&volume)
        || !scan_bitmap(&volume, false, report)) {
        return false;
    }

    uint32_t free_count;

    if (!nullfs_free_count(&free_count)
        || free_count != report->free_blocks) {
        return false;
    }

    if (repair && report->orphan_blocks) {
        if (!scan_bitmap(&volume, true, report)) {
            return false;
        }

        if (report->reclaimed_blocks
                != report->orphan_blocks
            || !nullfs_free_count(&free_count)
            || free_count != report->free_blocks
                + report->reclaimed_blocks) {
            return false;
        }
    }

    return true;
}
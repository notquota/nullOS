#include "nullfs.h"
#include "../drivers/ata.h"

#define SECTORS_PER_BLOCK \
    (NULLFS_BLOCK_SIZE / ATA_SECTOR_SIZE)

#define BITS_PER_BLOCK \
    (NULLFS_BLOCK_SIZE * 8u)

#define BITS_PER_SECTOR \
    (ATA_SECTOR_SIZE * 8u)

static struct nullfs_volume mounted_volume
    __attribute__((section(".data"))) = {0};

static bool mounted
    __attribute__((section(".data"))) = false;

static uint32_t free_blocks
    __attribute__((section(".data"))) = 0;

/*
 * Read a little-endian 32-bit integer.
 */
static uint32_t le32(const uint8_t *p)
{
    return (uint32_t)p[0]
        | ((uint32_t)p[1] << 8)
        | ((uint32_t)p[2] << 16)
        | ((uint32_t)p[3] << 24);
}

/*
 * Compare an eight-byte filesystem signature.
 */
static bool magic_matches(
    const uint8_t *p,
    const char *magic
)
{
    for (unsigned i = 0; i < 8; ++i) {
        if (p[i] != (uint8_t)magic[i]) {
            return false;
        }
    }

    return true;
}

/*
 * Calculate CRC32.
 */
static uint32_t crc32(
    const uint8_t *p,
    unsigned length
)
{
    uint32_t crc = 0xffffffffu;

    for (unsigned i = 0; i < length; ++i) {
        crc ^= p[i];

        for (unsigned bit = 0; bit < 8; ++bit) {
            crc = (crc >> 1)
                ^ ((crc & 1) ? 0xedb88320u : 0);
        }
    }

    return ~crc;
}

/*
 * Mount and validate the NullFS volume.
 */
bool nullfs_mount(void)
{
    uint8_t sector[ATA_SECTOR_SIZE];

    uint32_t capacity = ata_sector_count();

    mounted = false;

    if (capacity <= ATA_FS_START) {
        return false;
    }

    uint32_t available_blocks =
        (capacity - ATA_FS_START) / SECTORS_PER_BLOCK;

    if (!ata_read_sector(ATA_FS_START, sector)) {
        return false;
    }

    uint32_t blocks = le32(sector + 16);

    if (blocks == 0 || blocks > available_blocks)
        return false;

    if (!magic_matches(sector, "NULLFS01")
        || le32(sector + 8) != NULLFS_VERSION
        || le32(sector + 12) != NULLFS_BLOCK_SIZE
        || le32(sector + 36) != crc32(sector, 36)) {
        return false;
    }

    struct nullfs_volume volume = {
        .blocks = blocks,
        .bitmap_start = le32(sector + 20),
        .bitmap_blocks = le32(sector + 24),
        .root_block = le32(sector + 28),
        .first_data_block = le32(sector + 32)
    };

    uint32_t expected_bitmap =
        (blocks + BITS_PER_BLOCK - 1)
        / BITS_PER_BLOCK;

    if (volume.bitmap_start != 1
        || volume.bitmap_blocks != expected_bitmap
        || volume.root_block != 1 + expected_bitmap
        || volume.first_data_block != volume.root_block + 1
        || volume.first_data_block >= blocks) {
        return false;
    }

    /*
     * Scan the complete allocation bitmap.
     */
    uint32_t count = 0;

    uint32_t bitmap_start_lba =
        ATA_FS_START
        + volume.bitmap_start * SECTORS_PER_BLOCK;

    for (uint32_t i = 0;
         i < volume.bitmap_blocks * SECTORS_PER_BLOCK;
         ++i) {

        if (!ata_read_sector(
            bitmap_start_lba + i,
            sector
        )) {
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
             * Metadata blocks and nonexistent blocks
             * must always be marked unavailable.
             */
            if (block < volume.first_data_block
                || block >= blocks) {

                if (!used) {
                    return false;
                }

            } else if (!used) {
                ++count;
            }
        }
    }

    /*
     * Validate the root directory.
     */
    uint32_t root_lba =
        ATA_FS_START
        + volume.root_block * SECTORS_PER_BLOCK;

    if (!ata_read_sector(root_lba, sector)
        || !magic_matches(sector, "NFSROOT1")
        || le32(sector + 8) != NULLFS_VERSION
        || le32(sector + 12) != 0) {
        return false;
    }

    mounted_volume = volume;

    free_blocks = count;

    mounted = true;

    return true;
}

bool nullfs_get_volume(
    struct nullfs_volume *volume
)
{
    if (!mounted || !volume) {
        return false;
    }

    *volume = mounted_volume;

    return true;
}

/*
 * Verify that a block belongs to the data region.
 */
static bool data_block(uint32_t block)
{
    return mounted
        && block >= mounted_volume.first_data_block
        && block < mounted_volume.blocks;
}

/*
 * Convert a filesystem block into a disk LBA.
 */
static uint32_t block_lba(uint32_t block)
{
    return ATA_FS_START
        + block * SECTORS_PER_BLOCK;
}

/*
 * Find the bitmap sector describing a block.
 */
static uint32_t bitmap_lba(uint32_t block)
{
    return block_lba(mounted_volume.bitmap_start)
        + block / BITS_PER_SECTOR;
}

/*
 * Check a block's allocation bit.
 */
static bool allocated(
    const uint8_t *sector,
    uint32_t block
)
{
    uint32_t bit = block % BITS_PER_SECTOR;

    return (sector[bit / 8]
        & (1u << (bit % 8))) != 0;
}

/*
 * Update a block's allocation state.
 */
static bool update_bitmap(
    uint32_t block,
    uint8_t *sector,
    bool used
)
{
    uint32_t bit = block % BITS_PER_SECTOR;

    uint8_t mask = 1u << (bit % 8);

    if (used) {
        sector[bit / 8] |= mask;
    } else {
        sector[bit / 8] &= (uint8_t)~mask;
    }

    /*
     * Persist the modified allocation bitmap.
     */
    if (!ata_write_sector(
        bitmap_lba(block),
        sector
    )) {
        mounted = false;

        return false;
    }

    if (used) {
        --free_blocks;
    } else {
        ++free_blocks;
    }

    return true;
}

/*
 * Allocate a free filesystem block.
 */
bool nullfs_alloc_block(uint32_t *block)
{
    if (!mounted || !block || !free_blocks) {
        return false;
    }

    uint8_t sector[ATA_SECTOR_SIZE];

    uint8_t zero[ATA_SECTOR_SIZE];

    for (unsigned i = 0; i < ATA_SECTOR_SIZE; ++i) {
        zero[i] = 0;
    }

    uint32_t cached_lba = 0;

    for (uint32_t candidate =
             mounted_volume.first_data_block;

         candidate < mounted_volume.blocks;

         ++candidate) {

        uint32_t lba = bitmap_lba(candidate);

        if (lba != cached_lba) {
            if (!ata_read_sector(lba, sector)) {
                return false;
            }

            cached_lba = lba;
        }

        if (allocated(sector, candidate)) {
            continue;
        }

        /*
         * Clear all eight sectors before committing
         * the allocation.
         */
        for (unsigned i = 0;
             i < SECTORS_PER_BLOCK;
             ++i) {

            if (!ata_write_sector(
                block_lba(candidate) + i,
                zero
            )) {
                return false;
            }
        }

        if (!update_bitmap(
            candidate,
            sector,
            true
        )) {
            return false;
        }

        *block = candidate;

        return true;
    }

    return false;
}

/*
 * Release an allocated filesystem block.
 */
bool nullfs_free_block(uint32_t block)
{
    uint8_t sector[ATA_SECTOR_SIZE];

    if (!data_block(block)) {
        return false;
    }

    if (!ata_read_sector(
        bitmap_lba(block),
        sector
    )) {
        return false;
    }

    // Reject double-free operations.
    if (!allocated(sector, block)) {
        return false;
    }

    return update_bitmap(
        block,
        sector,
        false
    );
}

/*
 * Obtain the number of available data blocks.
 */
bool nullfs_free_count(uint32_t *count)
{
    if (!mounted || !count) {
        return false;
    }

    *count = free_blocks;

    return true;
}

/*
 * Check that a data block is allocated.
 */
static bool block_accessible(uint32_t block)
{
    uint8_t sector[ATA_SECTOR_SIZE];

    return data_block(block)
        && ata_read_sector(
            bitmap_lba(block),
            sector
        )
        && allocated(sector, block);
}

/*
 * Read an allocated 4 KiB data block.
 */
bool nullfs_read_block(
    uint32_t block,
    void *buffer
)
{
    if (!buffer || !block_accessible(block)) {
        return false;
    }

    uint8_t *bytes = buffer;

    for (unsigned i = 0;
         i < SECTORS_PER_BLOCK;
         ++i) {

        if (!ata_read_sector(
            block_lba(block) + i,
            bytes + i * ATA_SECTOR_SIZE
        )) {
            return false;
        }
    }

    return true;
}

/*
 * Write an allocated 4 KiB data block.
 */
bool nullfs_write_block(
    uint32_t block,
    const void *buffer
)
{
    if (!buffer || !block_accessible(block)) {
        return false;
    }

    const uint8_t *bytes = buffer;

    for (unsigned i = 0;
         i < SECTORS_PER_BLOCK;
         ++i) {

        if (!ata_write_sector(
            block_lba(block) + i,
            bytes + i * ATA_SECTOR_SIZE
        )) {
            return false;
        }
    }

    return true;
}
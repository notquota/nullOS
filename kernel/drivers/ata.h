#ifndef NULLOS_ATA_H
#define NULLOS_ATA_H

#include <stdbool.h>
#include <stdint.h>

#define ATA_SECTOR_SIZE 512u
#define ATA_MAX_SECTORS (1u << 28)
#define ATA_FS_START 131072u

/* Driver initialization */

bool ata_init(void);
int ata_boot_seed23(char hex[65]);

/* Device information */

const char *ata_last_error(void);

const char *ata_device_name(void);

uint32_t ata_sector_count(void);

/* Sector operations */

bool ata_read_sector(
    uint32_t lba,
    void *buffer
);

bool ata_write_sector(
    uint32_t lba,
    const void *buffer
);

#endif
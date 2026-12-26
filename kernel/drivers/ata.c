#include "ata.h"
#include "../arch/x86_64/io.h"


/* ATA registers and status flags */

enum {
    REG_DATA     = 0,
    REG_FEATURES = 1,
    REG_COUNT    = 2,
    REG_LOW      = 3,
    REG_MID      = 4,
    REG_HIGH     = 5,
    REG_DRIVE    = 6,
    REG_STATUS   = 7,
    REG_COMMAND  = 7,

    ERR  = 0x01,
    DRQ  = 0x08,
    DF   = 0x20,
    DRDY = 0x40,
    BSY  = 0x80,

    POLL_LIMIT = 1000000
};


/* Drive representation */

struct drive {
    uint16_t base;
    uint16_t control;

    uint8_t slave;

    bool lba48;

    uint32_t sectors;
};


#define DATA __attribute__((section(".data")))


static struct drive active DATA = {0};

static const char *error DATA =
    "ATA not initialized";


static const char *const names[] = {
    "Primary Master",
    "Primary Slave",
    "Secondary Master",
    "Secondary Slave"
};


/* Device information */

const char *ata_last_error(void)
{
    return error;
}


const char *ata_device_name(void)
{
    if (!active.sectors)
        return "None";

    unsigned index =
        (active.base == 0x170 ? 2 : 0) +
        active.slave;

    return names[index];
}


uint32_t ata_sector_count(void)
{
    return active.sectors;
}


/* Read ATA status */

static uint8_t status(
    const struct drive *d
)
{
    return inb(d->base + REG_STATUS);
}


/* ATA register settling delay */

static void delay(
    const struct drive *d
)
{
    for (unsigned i = 0; i < 4; ++i)
        (void)inb(d->control);
}


/* Wait for the selected device to become idle */

static bool quiet(
    const struct drive *d,
    bool allow_absent
)
{
    for (
        unsigned i = 0;
        i < POLL_LIMIT;
        ++i
    ) {
        uint8_t s = status(d);

        if (s == 0 || s == 0xff)
            return allow_absent;

        if (!(s & (BSY | DRQ)))
            return true;
    }

    return false;
}


/* Select an IDE device */

static bool select_drive(
    const struct drive *d,
    uint8_t mode
)
{
    if (!quiet(d, true))
        return false;

    outb(
        d->base + REG_DRIVE,
        mode | (d->slave << 4)
    );

    /* Disable ATA interrupts.
       This driver uses polling. */

    outb(d->control, 2);

    delay(d);

    return quiet(d, true);
}


/* Wait for command data or completion */

static bool phase(
    const struct drive *d,
    bool data
)
{
    for (
        unsigned i = 0;
        i < POLL_LIMIT;
        ++i
    ) {
        uint8_t s = status(d);

        if (s == 0 || s == 0xff)
            return false;

        if (s & BSY)
            continue;

        if (s & (ERR | DF))
            return false;

        if (
            data
                ? (s & DRQ)
                : ((s & DRDY) && !(s & DRQ))
        ) {
            return true;
        }
    }

    return false;
}


/* IDE device categories */

enum probe_result {
    ABSENT,
    OPTICAL,
    UNSUPPORTED,
    DISK
};


/* Detect and identify an IDE device */

static enum probe_result probe(
    struct drive *d
)
{
    uint16_t id[256];

    if (!select_drive(d, 0xa0))
        return UNSUPPORTED;


    uint8_t s = status(d);

    if (!s || s == 0xff)
        return ABSENT;


    /* Prepare IDENTIFY DEVICE */

    outb(d->base + REG_COUNT, 0);
    outb(d->base + REG_LOW, 0);
    outb(d->base + REG_MID, 0);
    outb(d->base + REG_HIGH, 0);

    outb(d->base + REG_COMMAND, 0xec);

    delay(d);


    /* Identify ATAPI optical devices */

    if (!phase(d, true)) {

        uint8_t mid =
            inb(d->base + REG_MID);

        uint8_t high =
            inb(d->base + REG_HIGH);

        if (
            (mid == 0x14 && high == 0xeb) ||
            (mid == 0x69 && high == 0x96)
        ) {
            return OPTICAL;
        }

        return UNSUPPORTED;
    }


    /* Read identification information */

    for (unsigned i = 0; i < 256; ++i)
        id[i] = inw(d->base + REG_DATA);

    delay(d);


    /* Validate ATA and LBA support */

    if (
        !phase(d, false) ||
        (id[0] & 0x8000) ||
        !(id[49] & (1u << 9))
    ) {
        return UNSUPPORTED;
    }


    /* Verify 512-byte logical sectors */

    if (
        (id[106] & 0xc000) == 0x4000 &&
        (id[106] & (1u << 12)) &&
        (
            id[117] != 256 ||
            id[118] != 0
        )
    ) {
        return UNSUPPORTED;
    }


    /* Obtain LBA28 capacity */

    uint64_t capacity =
        (uint32_t)id[60] |
        ((uint32_t)id[61] << 16);


    /* Detect LBA48 capability */

    if (
        (id[83] & 0xc400u) == 0x4400u
    ) {
        uint64_t extended =
            (uint64_t)id[100] |
            ((uint64_t)id[101] << 16) |
            ((uint64_t)id[102] << 32) |
            ((uint64_t)id[103] << 48);

        if (
            extended &&
            extended <= (UINT64_C(1) << 48)
        ) {
            capacity = extended;

            d->lba48 = true;
        }
    }


    /* Ensure the disk can contain NullFS */

    if (capacity <= ATA_FS_START)
        return UNSUPPORTED;


    /*
     * Accept larger disks without panicking.
     *
     * The current NullFS implementation
     * exposes a maximum of 128 GiB.
     */

    if (capacity > ATA_MAX_SECTORS)
        capacity = ATA_MAX_SECTORS;


    d->sectors = (uint32_t)capacity;

    return DISK;
}


/* Prepare a sector operation */

static bool begin(
    const struct drive *d,
    uint32_t lba,
    bool write, unsigned count
)
{
    if (!count || count>32 || lba >= d->sectors || count>d->sectors-lba)
        return false;


    uint8_t mode =
        d->lba48
            ? 0xe0
            : (0xe0 | ((lba >> 24) & 15));


    if (
        !select_drive(d, mode) ||
        !quiet(d, false)
    ) {
        return false;
    }


    /* LBA48 high-order register bytes */

    if (d->lba48) {

        outb(
            d->base + REG_FEATURES,
            0
        );

        outb(
            d->base + REG_COUNT,
            0
        );

        outb(
            d->base + REG_LOW,
            (uint8_t)(lba >> 24)
        );

        outb(d->base + REG_MID, 0);
        outb(d->base + REG_HIGH, 0);
    }


    /* Common low-order registers */

    outb(d->base + REG_FEATURES, 0);

    outb(d->base + REG_COUNT, (uint8_t)count);

    outb(
        d->base + REG_LOW,
        (uint8_t)lba
    );

    outb(
        d->base + REG_MID,
        (uint8_t)(lba >> 8)
    );

    outb(
        d->base + REG_HIGH,
        (uint8_t)(lba >> 16)
    );


    /* Select the appropriate PIO command */

    uint8_t command;

    if (d->lba48) {
        command = write ? 0x34 : 0x24;
    } else {
        command = write ? 0x30 : 0x20;
    }


    outb(
        d->base + REG_COMMAND,
        command
    );

    delay(d);

    return phase(d, true);
}


/* Read a specific device */

static bool read_sector(
    const struct drive *d,
    uint32_t lba,
    void *buffer
)
{
    if (
        !buffer ||
        !begin(d, lba, false,1)
    ) {
        return false;
    }


    uint8_t *p = buffer;

    for (
        unsigned i = 0;
        i < ATA_SECTOR_SIZE;
        i += 2
    ) {
        uint16_t word =
            inw(d->base + REG_DATA);

        p[i] = (uint8_t)word;

        p[i + 1] =
            (uint8_t)(word >> 8);
    }

    delay(d);

    return phase(d, false);
}


/* Decode little-endian integers */

static uint32_t le32(
    const uint8_t *p
)
{
    return
        (uint32_t)p[0] |
        ((uint32_t)p[1] << 8) |
        ((uint32_t)p[2] << 16) |
        ((uint32_t)p[3] << 24);
}


/* Calculate filesystem CRC32 */

static uint32_t crc32(
    const uint8_t *p,
    unsigned length
)
{
    uint32_t crc = 0xffffffffu;

    while (length--) {

        crc ^= *p++;

        for (unsigned i = 0; i < 8; ++i) {

            crc =
                (crc >> 1) ^
                (
                    (crc & 1)
                        ? 0xedb88320u
                        : 0
                );
        }
    }

    return ~crc;
}


/* Compare an eight-byte signature */

static bool magic(
    const uint8_t *p,
    const char *signature
)
{
    for (unsigned i = 0; i < 8; ++i) {
        if (p[i] != (uint8_t)signature[i])
            return false;
    }

    return true;
}


/* Locate a valid NullFS volume */

static bool has_nullfs(
    const struct drive *d
)
{
    uint8_t b[ATA_SECTOR_SIZE];


    if (!read_sector(d, ATA_FS_START, b))
        return false;


    /* Validate filesystem superblock */

    if (
        !magic(b, "NULLFS01") ||
        le32(b + 8) != 1 ||
        le32(b + 12) != 4096 ||
        le32(b + 36) != crc32(b, 36)
    ) {
        return false;
    }


    /* Validate filesystem capacity */

    uint32_t blocks = le32(b + 16);

    uint32_t available =
        (d->sectors - ATA_FS_START) / 8;

    if (!blocks || blocks > available)
        return false;


    /* Validate allocation bitmap layout */

    uint32_t bitmap =
        (blocks + 32767u) / 32768u;

    uint32_t root = 1 + bitmap;


    if (
        le32(b + 20) != 1 ||
        le32(b + 24) != bitmap ||
        le32(b + 28) != root ||
        le32(b + 32) != root + 1 ||
        root + 1 >= blocks
    ) {
        return false;
    }


    /* Validate root directory */

    uint32_t root_lba =
        ATA_FS_START + root * 8;


    if (!read_sector(d, root_lba, b))
        return false;


    return
        magic(b, "NFSROOT1") &&
        le32(b + 8) == 1 &&
        le32(b + 12) == 0;
}


/* Initialize and discover storage devices */

bool ata_init(void)
{
    active = (struct drive){0};

    struct drive found = {0};


    unsigned disks = 0;
    unsigned optical = 0;
    unsigned unsupported = 0;
    unsigned matches = 0;


    /* Scan both IDE controllers */

    for (
        unsigned channel = 0;
        channel < 2;
        ++channel
    ) {

        /* Scan master and slave */

        for (
            unsigned slave = 0;
            slave < 2;
            ++slave
        ) {

            struct drive d = {

                .base =
                    channel
                        ? 0x170
                        : 0x1f0,

                .control =
                    channel
                        ? 0x376
                        : 0x3f6,

                .slave = (uint8_t)slave
            };


            switch (probe(&d)) {

                case OPTICAL:

                    ++optical;
                    break;


                case UNSUPPORTED:

                    ++unsupported;
                    break;


                case ABSENT:

                    break;


                case DISK:

                    ++disks;

                    if (has_nullfs(&d)) {

                        found = d;

                        ++matches;
                    }

                    break;
            }
        }
    }


    /* Reject missing or ambiguous volumes */

    if (matches != 1) {

        if (matches > 1) {

            error =
                "ATA: Multiple NullFS disks; "
                "attach only one";

        } else if (disks) {

            error =
                "ATA: Hard disk found but "
                "no valid NullFS volume";

        } else if (optical) {

            error =
                "ATA: Optical drive found; "
                "no supported IDE hard disk";

        } else if (unsupported) {

            error =
                "ATA: IDE device did not "
                "respond or is unsupported";

        } else {

            error =
                "ATA: No IDE devices found";
        }

        return false;
    }


    /* Activate the discovered disk */

    if (
        !select_drive(&found, 0xa0) ||
        !quiet(&found, false)
    ) {
        error =
            "ATA: Selected disk "
            "became unavailable";

        return false;
    }


    active = found;

    error = "No error";

    return true;
}


/* Public sector read operation */

bool ata_read_sector(
    uint32_t lba,
    void *buffer
)
{
    if (!active.sectors)
        return false;

    return read_sector(
        &active,
        lba,
        buffer
    );
}


/* File writes remain confined to NullFS. The private boot writer below
 * validates the inactive slot, release and handoff before invoking this. */
static bool write_internal11(uint32_t lba,const void *buffer,bool flush)
{
    if (!buffer || !active.sectors || !begin(&active,lba,true,1)) return false;
    const uint8_t *p = buffer;


    for (
        unsigned i = 0;
        i < ATA_SECTOR_SIZE;
        i += 2
    ) {

        uint16_t word =
            p[i] |
            ((uint16_t)p[i + 1] << 8);

        outw(
            active.base + REG_DATA,
            word
        );
    }


    delay(&active);

    if (!phase(&active, false))
        return false;


    if (!flush) return true;
    /* Flush drive write cache */

    outb(
        active.base + REG_COMMAND,

        active.lba48
            ? 0xea
            : 0xe7
    );


    delay(&active);

    return phase(&active, false);
}

bool ata_write_sector(uint32_t lba,const void *buffer)
{
    return lba>=ATA_FS_START && write_internal11(lba,buffer,true);
}


bool ata_sync12(void)
{
    if(!active.sectors || !select_drive(&active,0xe0) || !quiet(&active,false))return false;
    outb(active.base+REG_COMMAND,active.lba48?0xea:0xe7);
    delay(&active);
    return phase(&active,false);
}
/* The burst path is private to the two checked slot ranges. Poll DRQ for
 * every sector; retain single-sector, header-last commits and flushes. */
static bool burst12(uint32_t lba,uint8_t *buf,unsigned count,bool write)
{
    if(!buf || !begin(&active,lba,write,count))return false;
    uint16_t port=active.base+REG_DATA;
    for(unsigned i=0;i<count;i++){
        if(i && !phase(&active,true))return false;
        unsigned words=256;
        uint8_t *ptr=buf+512*i;
        if(write)__asm__ volatile("cld; rep outsw":"+S"(ptr),"+c"(words):"d"(port):"memory");
        else __asm__ volatile("cld; rep insw":"+D"(ptr),"+c"(words):"d"(port):"memory");
        delay(&active);
    }
    return phase(&active,false);
}
#define REAL_ATA12 1
#include "slots11.inc"

/* Sector 34 is reserved only on explicitly personalized A/B disks.
 * Consume the old seed only after committing and verifying its successor.
 * No interface accepts a caller-selected sector or replacement bytes. */
int ata_boot_seed23(char hex[65])
{
    enum { SECTOR=34 };
    static const char digits[]="0123456789abcdef";
    uint8_t disk[512]={0},verify[512]={0},digest[32]={0},session[32]={0};
    int result=0;
    if(!ata_read_sector(33,verify) ||
       !crypto_equal(verify,(const uint8_t *)"NULVDI11",8) ||
       !ata_read_sector(SECTOR,disk) ||
       !crypto_equal(disk,(const uint8_t *)"NULRNG23",8)) goto done;
    result=-1;
    if(!crypto_equal(disk+8,verify+8,8)) goto done;
    for(unsigned i=80;i<512;i++) if(disk[i]) goto done;
    sha713(disk,48,digest);
    if(!crypto_equal(digest,disk+48,32)) goto done;
    /* Distinct domains for the in-memory generator and the next boot. */
    disk[48]=1;
    sha713(disk,49,session);
    disk[48]=2;
    sha713(disk,49,digest);
    for(unsigned i=0;i<32;i++) disk[16+i]=digest[i];
    sha713(disk,48,disk+48);
    if(!write_internal11(SECTOR,disk,true) ||
       !ata_read_sector(SECTOR,verify) || !crypto_equal(disk,verify,512)) goto done;
    for(unsigned i=0;i<32;i++){
        hex[2*i]=digits[session[i]>>4];
        hex[2*i+1]=digits[session[i]&15];
    }
    hex[64]=0;
    result=1;
done:
    crypto_wipe(disk,sizeof disk);
    crypto_wipe(verify,sizeof verify);
    crypto_wipe(session,sizeof session);
    crypto_wipe(digest,sizeof digest);
    return result;
}

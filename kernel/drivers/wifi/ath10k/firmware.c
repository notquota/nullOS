#include "firmware.h"

#include <stdbool.h>

/* ======================================================
 * EMBEDDED FIRMWARE
 * ====================================================== */

#define DIR "firmware/ath10k/QCA9377/hw1.0/"

__asm__(
    ".pushsection .rodata, \"a\"\n"

    ".balign 4\n"

    "qfw_start:\n"
#ifndef NULLOS_NO_QCA_BLOBS
    ".incbin \"" DIR "firmware-6.bin\"\n"
#endif
    "qfw_end:\n"

    ".balign 4\n"

    "qbd_start:\n"
#ifndef NULLOS_NO_QCA_BLOBS
    ".incbin \"" DIR "board-2.bin\"\n"
#endif
    "qbd_end:\n"

    ".popsection\n"
);

extern const uint8_t qfw_start[];
extern const uint8_t qfw_end[];

extern const uint8_t qbd_start[];
extern const uint8_t qbd_end[];


/* ======================================================
 * LITTLE-ENDIAN DECODING
 * ====================================================== */

static uint32_t le(const uint8_t *p)
{
    return
        p[0] |
        ((uint32_t)p[1] << 8) |
        ((uint32_t)p[2] << 16) |
        ((uint32_t)p[3] << 24);
}


/* ======================================================
 * BINARY COMPARISON
 * ====================================================== */

static bool eq(
    AthBlob blob,
    const char *str,
    size_t n
)
{
    if (blob.n < n)
        return false;

    for (size_t i = 0; i < n; i++) {

        if (blob.p[i] != (uint8_t)str[i])
            return false;
    }

    return true;
}


/* ======================================================
 * CONTAINER HEADER VALIDATION
 * ====================================================== */

static bool header(
    AthBlob *blob,
    const char *magic,
    size_t n
)
{
    size_t skip =
        (n + 3) & ~(size_t)3;

    if (blob->n < skip ||
        !eq(*blob, magic, n))
        return false;

    blob->p += skip;

    blob->n -= skip;

    return true;
}


/* ======================================================
 * INFORMATION ELEMENT PARSER
 *
 * Each element contains:
 *
 * uint32_t identifier
 * uint32_t length
 * uint8_t  data[length]
 *
 * Records use four-byte alignment.
 * ====================================================== */

static bool next(
    AthBlob *blob,
    uint32_t *id,
    AthBlob *value
)
{
    if (blob->n < 8)
        return false;

    size_t n = le(blob->p + 4);

    size_t padded =
        (n + 3) & ~(size_t)3;

    if (padded < n ||
        padded > blob->n - 8)
        return false;

    *id = le(blob->p);

    *value = (AthBlob){
        blob->p + 8,
        n
    };

    blob->p += 8 + padded;

    blob->n -= 8 + padded;

    return true;
}


/* ======================================================
 * QCA9377 FIRMWARE PARSER
 * ====================================================== */

static const char *parse(
    AthBlob firmware,
    AthBlob boards,
    AthBundle *bundle
)
{
    /*
     * PCI identification reported by your laptop.
     */

    static const char key[] =
        "bus=pci,vendor=168c,device=0042,"
        "subsystem-vendor=11ad,subsystem-device=08a6";

    /*
     * Validate firmware signature.
     */

    if (!header(
        &firmware,
        "QCA-ATH10K",
        sizeof "QCA-ATH10K"
    )) {

        return "Bad firmware header.";
    }

    /*
     * Validate board database signature.
     */

    if (!header(
        &boards,
        "QCA-ATH10K-BOARD",
        sizeof "QCA-ATH10K-BOARD"
    )) {

        return "Bad board header.";
    }


    /* ==================================================
     * EXTRACT FIRMWARE INFORMATION
     * ================================================== */

    while (firmware.n) {

        AthBlob value;

        uint32_t id;

        if (!next(
            &firmware,
            &id,
            &value
        )) {

            return "Malformed firmware record.";
        }

        /*
         * Firmware version.
         */

        if (id == 0) {

            size_t i = 0;

            for (;
                 i < value.n &&
                 i + 1 < sizeof bundle->version &&
                 value.p[i];
                 i++) {

                bundle->version[i] =
                    value.p[i] >= 32 &&
                    value.p[i] < 127
                        ? (char)value.p[i]
                        : '?';
            }

            bundle->version[i] = 0;
        }

        /*
         * Main executable firmware image.
         */

        else if (id == 3) {

            if (bundle->image.p ||
                !value.n)
                return "Invalid firmware image.";

            bundle->image = value;
        }

        /*
         * OTP initialization image.
         */

        else if (id == 4) {

            if (bundle->otp.p)
                return "Duplicate OTP image.";

            bundle->otp = value;
        }
    }

    if (!bundle->image.n)
        return "No firmware image.";


    /* ==================================================
     * PROCESS BOARD DATABASE
     * ================================================== */

    while (boards.n) {

        AthBlob group;

        uint32_t id;

        if (!next(
            &boards,
            &id,
            &group
        )) {

            return "Malformed board group.";
        }

        if (id != 0)
            continue;

        bool match = false;

        while (group.n) {

            AthBlob value;

            if (!next(
                &group,
                &id,
                &value
            )) {

                return "Malformed board record.";
            }

            /*
             * Board identification string.
             */

            if (id == 0 &&
                value.n == sizeof key - 1 &&
                eq(value, key, value.n)) {

                match = true;
            }

            /*
             * Board configuration data.
             */

            if (id == 1) {

                if (!value.n)
                    return "Empty board data.";

                bundle->records++;

                if (match) {

                    if (bundle->board.p)
                        return "Ambiguous board match.";

                    /* Preserve actual board record length. */

                    bundle->board = value;
                }

                match = false;
            }
        }
    }

    if (!bundle->records)
        return "No board records.";

    return 0;
}


/* ======================================================
 * PUBLIC FIRMWARE LOADING INTERFACE
 * ====================================================== */

const char *ath9377_load(
    AthBundle *out
)
{
    if (!out)
        return "Missing output.";

    *out = (AthBundle){0};

    AthBundle temporary = {0};

    AthBlob firmware = {
        qfw_start,

        (uintptr_t)qfw_end -
        (uintptr_t)qfw_start
    };

    AthBlob boards = {
        qbd_start,

        (uintptr_t)qbd_end -
        (uintptr_t)qbd_start
    };

    if(!firmware.n || !boards.n)return "Optional QCA9377 diagnostic blobs unavailable.";
    const char *error = parse(
        firmware,
        boards,
        &temporary
    );

    if (!error)
        *out = temporary;

    return error;
}
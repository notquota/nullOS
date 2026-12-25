#pragma once

#include "release.h"
#include "crypto.h"

/*
 * A/B disk format.
 *
 * The slot payload is now a kernel envelope, NOT an ISO.
 * All disk fields are byte-oriented.
 */

enum {
    BASE11 = 32768,
    SPAN11 = 49152,
    HEADER11 = 1536,
    LIMIT11 = SPAN11 * 512 - HEADER11,

    KERNEL_HEADER11 = 16,

    MAGIC11 = 0x41423110
};

static inline unsigned little11(const uint8_t *p)
{
    return p[0]
        | (unsigned)p[1] << 8
        | (unsigned)p[2] << 16
        | (unsigned)p[3] << 24;
}

/* Find the signed system row in a release catalog. */
static inline const uint8_t *system11(
    const uint8_t *cat,
    unsigned n
)
{
    if (!catalog_ok(cat, n))
        return 0;

    for (unsigned j = 8; j < n - 256; j += 64) {
        const uint8_t *r = cat + j;

        if (!crypto_equal(
            r,
            (const uint8_t *)"system",
            7
        ))
            continue;

        unsigned len = be713(r + 28);

        if (
            be713(r + 24) != be713(cat + 4) ||
            len < KERNEL_HEADER11 + 11 ||
            len > LIMIT11 ||
            len % 512
        )
            return 0;

        return r;
    }

    return 0;
}

/* Validate an A/B slot header and recover its catalog row. */
static inline const uint8_t *row11(const uint8_t *h)
{
    if (!crypto_equal(
        h,
        (const uint8_t *)"NULAB011",
        8
    ))
        return 0;

    return system11(
        h + 16,
        little11(h + 8)
    );
}

/*
 * Validate a signed kernel envelope.
 *
 * Envelope:
 *   +0  "NULKIMG1"
 *   +8  raw kernel length
 *   +12 byte-sum checksum
 *   +16 raw kernel
 *
 * The complete envelope is authenticated by payload_ok().
 */
static inline unsigned kernel11(
    const uint8_t *row,
    const uint8_t *image
)
{
    if (!row || !image)
        return 0;

    unsigned size = be713(row + 28);

    if (
        size < KERNEL_HEADER11 + 11 ||
        size > LIMIT11 ||
        size % 512
    )
        return 0;

    if (!payload_ok(row, image, size))
        return 0;

    if (!crypto_equal(
        image,
        (const uint8_t *)"NULKIMG1",
        8
    ))
        return 0;

    unsigned n = little11(image + 8);
    unsigned expected = little11(image + 12);

    if (
        n < 11 ||
        n > size - KERNEL_HEADER11 ||
        size - KERNEL_HEADER11 - n >= 512
    )
        return 0;

    const uint8_t *k = image + KERNEL_HEADER11;

    if (
        k[0] != 0xeb ||
        k[1] != 8 ||
        !crypto_equal(
            k + 2,
            (const uint8_t *)"NULK0011",
            8
        )
    )
        return 0;

    unsigned sum = 0;

    for (unsigned j = 0; j < n; j++)
        sum += k[j];

    if (sum != expected)
        return 0;

    /* Reject nonzero padding. */
    for (
        unsigned j = KERNEL_HEADER11 + n;
        j < size;
        j++
    ) {
        if (image[j])
            return 0;
    }

    return n;
}

/* Select the newest valid slot, honoring a manual A/B selection. */
static inline int choose11(
    const uint8_t *a,
    const uint8_t *b,
    unsigned key,
    unsigned *length
)
{
    const uint8_t *ra = row11(a);
    const uint8_t *rb = row11(b);

    unsigned x = kernel11(ra, a + HEADER11);
    unsigned y = kernel11(rb, b + HEADER11);

    if (!x && !y)
        return -1;

    if (
        y &&
        (
            !x ||
            key == 'B' ||
            (
                key != 'A' &&
                be713(rb + 24) > be713(ra + 24)
            )
        )
    ) {
        *length = y;
        return 1;
    }

    *length = x;
    return 0;
}
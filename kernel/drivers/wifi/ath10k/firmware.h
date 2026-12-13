#pragma once

#include <stdint.h>
#include <stddef.h>

/* ======================================================
 * ATH10K BINARY DATA
 * ====================================================== */

typedef struct {
    const uint8_t *p;

    size_t n;
} AthBlob;


/* ======================================================
 * ATH10K FIRMWARE BUNDLE
 * ====================================================== */

typedef struct {
    AthBlob image;

    AthBlob otp;

    AthBlob board;

    unsigned records;

    char version[80];

} AthBundle;


/* ======================================================
 * FIRMWARE LOADER
 * ====================================================== */

const char *ath9377_load(
    AthBundle *out
);
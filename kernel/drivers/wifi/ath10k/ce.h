#pragma once

#include "firmware.h"

/* Copy Engine statistics. */

typedef struct {
    size_t bytes;

    size_t descriptors;

    size_t wraps;

} CeStats;


/* Copy Engine software self-test. */

const char *ce_test(
    CeStats *stats
);

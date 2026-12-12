#include "config.h"
#include "../fs/directory.h"

#define RECORD_SIZE 73u
#define HOST_OFFSET 8u
#define CLOCK_OFFSET 72u

static const uint8_t magic[8] = "NULCFG01";

bool config_valid_hostname(const char *s)
{
    if (!s || !*s)
        return false;

    unsigned n = 0;

    while (s[n]) {
        if (n == CONFIG_HOST_MAX)
            return false;

        char c = s[n];

        if (!(
            (c >= 'a' && c <= 'z') ||
            (c >= '0' && c <= '9') ||
            c == '-'
        ))
            return false;

        ++n;
    }

    return s[0] != '-' && s[n - 1] != '-';
}

bool config_load(struct system_config *out)
{
    if (!out)
        return false;

    uint8_t data[RECORD_SIZE];
    uint32_t n;

    if (!nullfs_read_file(
        CONFIG_PATH,
        data,
        sizeof(data),
        &n
    ) || n != sizeof(data))
        return false;

    /* Validate the record identifier. */

    for (unsigned i = 0; i < 8; ++i) {
        if (data[i] != magic[i])
            return false;
    }

    /* Validate the stored settings. */

    if (data[CLOCK_OFFSET] > 1 ||
        data[CLOCK_OFFSET - 1] != 0 ||
        !config_valid_hostname(
            (const char *)(data + HOST_OFFSET)
        ))
        return false;

    for (unsigned i = 0; i <= CONFIG_HOST_MAX; ++i)
        out->hostname[i] =
            (char)data[HOST_OFFSET + i];

    out->clock_24h = data[CLOCK_OFFSET] == 1;

    return true;
}

bool config_save(const struct system_config *config)
{
    if (!config ||
        !config_valid_hostname(config->hostname))
        return false;

    uint8_t data[RECORD_SIZE] = {0};

    for (unsigned i = 0; i < 8; ++i)
        data[i] = magic[i];

    for (unsigned i = 0; config->hostname[i]; ++i)
        data[HOST_OFFSET + i] =
            (uint8_t)config->hostname[i];

    data[CLOCK_OFFSET] =
        config->clock_24h ? 1 : 0;

    /* Save to NullFS. */

    if (!nullfs_write_file(
        CONFIG_PATH,
        data,
        sizeof(data)
    ))
        return false;

    /* Verify the stored record. */

    uint8_t check[RECORD_SIZE];
    uint32_t n;

    if (!nullfs_read_file(
        CONFIG_PATH,
        check,
        sizeof(check),
        &n
    ) || n != sizeof(check))
        return false;

    for (unsigned i = 0; i < sizeof(data); ++i) {
        if (data[i] != check[i])
            return false;
    }

    return true;
}

bool config_init(struct system_config *out)
{
    if (!out)
        return false;

    struct nullfs_entry entry;

    if (nullfs_lookup(CONFIG_PATH, &entry)) {

        if (entry.type != NULLFS_FILE)
            return false;

        if (entry.size)
            return config_load(out);

    } else if (!nullfs_create_entry(
        CONFIG_PATH,
        NULLFS_FILE,
        0
    )) {
        return false;
    }

    /* Default configuration for new installations. */

    struct system_config defaults = {
        .hostname = "nullos",
        .clock_24h = true
    };

    return config_save(&defaults) &&
           config_load(out);
}
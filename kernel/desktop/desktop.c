#include "desktop.h"

#include "../security/account.h"
#include "../fs/directory.h"

#define RECORD_SIZE 16u
#define DESKTOP_PATH_SIZE 96u

static const uint8_t magic[8] = {
    'N', 'U', 'L', 'D', 'S', 'K', '0', '1'
};

static bool path_for(char *out, const char *profile)
{
    static const char prefix[] = "/home/";
    static const char suffix[] = "/.config/desktop.conf";

    if (!out || !account_valid_name(profile))
        return false;

    unsigned n = 0;

    for (unsigned i = 0; prefix[i]; ++i) {
        if (n + 1 >= DESKTOP_PATH_SIZE)
            return false;
        out[n++] = prefix[i];
    }

    for (unsigned i = 0; profile[i]; ++i) {
        if (n + 1 >= DESKTOP_PATH_SIZE)
            return false;
        out[n++] = profile[i];
    }

    for (unsigned i = 0; suffix[i]; ++i) {
        if (n + 1 >= DESKTOP_PATH_SIZE)
            return false;
        out[n++] = suffix[i];
    }

    out[n] = 0;
    return true;
}

static bool valid(const struct desktop_config *c)
{
    return c &&
        c->accent <= 15 &&
        c->terminal_opacity >= 20 &&
        c->terminal_opacity <= 100 &&
        c->appbar_position <= 2 &&
        (c->open_clicks == 2 || c->open_clicks == 3);
}

void desktop_config_defaults(struct desktop_config *out)
{
    if (!out)
        return;

    *out = (struct desktop_config) {
        .accent = 11,
        .terminal_opacity = 90,
        .appbar_position = DESKTOP_APPBAR_FLOATING,
        .open_clicks = 2,
        .clock_24h = true,
        .show_seconds = true,
        .show_date = true,
        .show_username = true
    };
}

bool desktop_config_load(
    const char *profile,
    struct desktop_config *out
)
{
    char path[DESKTOP_PATH_SIZE];
    uint8_t data[RECORD_SIZE] = {0};
    uint32_t length = 0;

    if (!out ||
        !path_for(path, profile) ||
        !nullfs_read_file(path, data, sizeof(data), &length) ||
        length != sizeof(data)) {
        return false;
    }

    for (unsigned i = 0; i < 8; ++i) {
        if (data[i] != magic[i])
            return false;
    }

    if (data[8] > 15 ||
        data[9] < 20 ||
        data[9] > 100 ||
        data[10] > 2 ||
        (data[11] != 2 && data[11] != 3) ||
        (data[12] & 0xf0u) ||
        data[13] || data[14] || data[15]) {
        return false;
    }

    out->accent = data[8];
    out->terminal_opacity = data[9];
    out->appbar_position = data[10];
    out->open_clicks = data[11];

    out->clock_24h = (data[12] & 1) != 0;
    out->show_seconds = (data[12] & 2) != 0;
    out->show_date = (data[12] & 4) != 0;
    out->show_username = (data[12] & 8) != 0;

    return true;
}

bool desktop_config_save(
    const char *profile,
    const struct desktop_config *config
)
{
    char path[DESKTOP_PATH_SIZE];
    struct nullfs_entry entry;

    if (!valid(config) || !path_for(path, profile))
        return false;

    if (!nullfs_lookup(path, &entry))
        return false;

    if (entry.type != NULLFS_FILE)
        return false;

    uint8_t data[RECORD_SIZE] = {0};

    for (unsigned i = 0; i < 8; ++i)
        data[i] = magic[i];

    data[8] = config->accent;
    data[9] = config->terminal_opacity;
    data[10] = config->appbar_position;
    data[11] = config->open_clicks;

    data[12] =
        (config->clock_24h ? 1 : 0) |
        (config->show_seconds ? 2 : 0) |
        (config->show_date ? 4 : 0) |
        (config->show_username ? 8 : 0);

    if (!nullfs_write_file(path, data, sizeof(data)))
        return false;

    struct desktop_config verify;

    return desktop_config_load(profile, &verify) &&
        verify.accent == config->accent &&
        verify.terminal_opacity == config->terminal_opacity &&
        verify.appbar_position == config->appbar_position &&
        verify.open_clicks == config->open_clicks &&
        verify.clock_24h == config->clock_24h &&
        verify.show_seconds == config->show_seconds &&
        verify.show_date == config->show_date &&
        verify.show_username == config->show_username;
}

#ifndef NULLOS_DESKTOP_CONFIG_H
#define NULLOS_DESKTOP_CONFIG_H

#include <stdbool.h>
#include <stdint.h>

enum desktop_appbar_position {
    DESKTOP_APPBAR_FLOATING = 0,
    DESKTOP_APPBAR_LEFT = 1,
    DESKTOP_APPBAR_RIGHT = 2
};

struct desktop_config {
    uint8_t accent;
    uint8_t terminal_opacity;
    uint8_t appbar_position;
    uint8_t open_clicks;

    bool clock_24h;
    bool show_seconds;
    bool show_date;
    bool show_username;
};

void desktop_config_defaults(struct desktop_config *out);

bool desktop_config_load(
    const char *profile,
    struct desktop_config *out
);

bool desktop_config_save(
    const char *profile,
    const struct desktop_config *config
);

#endif

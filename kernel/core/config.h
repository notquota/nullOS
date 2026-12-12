#ifndef NULLOS_CONFIG_H
#define NULLOS_CONFIG_H

#include <stdbool.h>

#define CONFIG_HOST_MAX 63u
#define CONFIG_PATH "/etc/nullos.conf"

struct system_config {
    char hostname[CONFIG_HOST_MAX + 1];
    bool clock_24h;
};

bool config_load(struct system_config *out);

bool config_init(struct system_config *out);

bool config_save(const struct system_config *config);

bool config_valid_hostname(const char *hostname);

#endif
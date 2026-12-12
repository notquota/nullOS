#ifndef NULLOS_ACCOUNT_H
#define NULLOS_ACCOUNT_H

#include <stdbool.h>

#define ACCOUNT_NAME_MAX 32u
#define ACCOUNT_PASSWORD_MAX 64u

enum account_state {
    ACCOUNT_PENDING,
    ACCOUNT_CONFIGURED,
    ACCOUNT_INVALID
};

enum account_result {
    ACCOUNT_OK,
    ACCOUNT_ALREADY_EXISTS,
    ACCOUNT_BAD_NAME,
    ACCOUNT_BAD_PASSWORD,
    ACCOUNT_NO_ENTROPY,
    ACCOUNT_STORAGE_ERROR,
    ACCOUNT_AUTH_FAILED
};

enum account_state account_status(void);

bool account_valid_name(const char *name);

bool account_root_name(
    char name[ACCOUNT_NAME_MAX + 1]
);

enum account_result account_create_root(
    const char *name,
    const char *password
);

bool account_authenticate_root(
    const char *name,
    const char *password
);

enum account_result account_update_root(
    const char *name,
    const char *current_password,
    const char *new_name,
    const char *new_password
);

#endif
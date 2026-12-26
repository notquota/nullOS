#ifndef NULLOS_CRYPTO_H
#define NULLOS_CRYPTO_H

#include <stdbool.h>
#include <stdint.h>

#define CRYPTO_SALT_SIZE 16u
#define CRYPTO_HASH_SIZE 32u
#define CRYPTO_ROUNDS 600000u

void crypto_wipe(void *data, unsigned size);

void account_key_timing(void);
bool account_salt(uint8_t salt[16]);
bool crypto_random_salt(
    uint8_t salt[CRYPTO_SALT_SIZE]
);

bool crypto_derive(
    const char *password,
    const uint8_t salt[CRYPTO_SALT_SIZE],
    uint8_t hash[CRYPTO_HASH_SIZE]
);

bool crypto_equal(
    const uint8_t *a,
    const uint8_t *b,
    unsigned size
);

#endif
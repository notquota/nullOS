#include "account.h"
#include "crypto.h"
#include "../fs/directory.h"

#define ACCOUNT_PATH "/root/.account"

#define OLD_SIZE 56u
#define NAME_OFFSET 56u

#define RECORD_SIZE \
    (NAME_OFFSET + ACCOUNT_NAME_MAX + 1u)

static const uint8_t magic[8] = "NULACC02";
static const uint8_t old_magic[8] = "NULACC01";

static bool equal(
    const char *a,
    const char *b
)
{
    while (*a && *a == *b) {
        ++a;
        ++b;
    }

    return *a == *b;
}

bool account_valid_name(const char *name)
{
    if (!name || !*name)
        return false;

    for (unsigned i = 0; name[i]; ++i) {
        unsigned char c = name[i];

        if (i >= ACCOUNT_NAME_MAX)
            return false;

        if (!(
            (c >= 'a' && c <= 'z') ||
            (i && c >= '0' && c <= '9') ||
            (i && (c == '_' || c == '-'))
        )) {
            return false;
        }
    }

    return !equal(name, "nullos");
}

static bool valid_password(
    const char *password
)
{
    if (!password)
        return false;

    for (unsigned i = 0; password[i]; ++i) {
        if (
            i >= ACCOUNT_PASSWORD_MAX ||
            (unsigned char)password[i] < 32 ||
            (unsigned char)password[i] > 126
        ) {
            return false;
        }
    }

    return true;
}

static enum account_state load(
    uint8_t record[RECORD_SIZE]
)
{
    struct nullfs_entry entry;
    uint32_t count;

    crypto_wipe(record, RECORD_SIZE);

    if (!nullfs_lookup(ACCOUNT_PATH, &entry))
        return ACCOUNT_PENDING;

    if (
        entry.type != NULLFS_FILE ||
        (
            entry.size != OLD_SIZE &&
            entry.size != RECORD_SIZE
        ) ||
        !nullfs_read_file(
            ACCOUNT_PATH,
            record,
            RECORD_SIZE,
            &count
        ) ||
        count != entry.size
    ) {
        return ACCOUNT_INVALID;
    }

    if (
        count == OLD_SIZE &&
        crypto_equal(record, old_magic, 8)
    ) {
        record[NAME_OFFSET] = 'r';
        record[NAME_OFFSET + 1] = 'o';
        record[NAME_OFFSET + 2] = 'o';
        record[NAME_OFFSET + 3] = 't';

        return ACCOUNT_CONFIGURED;
    }

    if (
        count != RECORD_SIZE ||
        !crypto_equal(record, magic, 8) ||
        record[RECORD_SIZE - 1] != 0 ||
        !account_valid_name(
            (const char *)(record + NAME_OFFSET)
        )
    ) {
        return ACCOUNT_INVALID;
    }

    return ACCOUNT_CONFIGURED;
}

enum account_state account_status(void)
{
    uint8_t record[RECORD_SIZE];

    enum account_state state = load(record);

    crypto_wipe(record, sizeof(record));

    return state;
}

bool account_root_name(
    char name[ACCOUNT_NAME_MAX + 1]
)
{
    if (!name)
        return false;

    uint8_t record[RECORD_SIZE];

    bool ok = load(record) == ACCOUNT_CONFIGURED;

    for (unsigned i = 0; i <= ACCOUNT_NAME_MAX; ++i) {
        name[i] = ok
            ? (char)record[NAME_OFFSET + i]
            : 0;
    }

    crypto_wipe(record, sizeof(record));

    return ok;
}

enum account_result account_create_root(
    const char *name,
    const char *password
)
{
    enum account_state state = account_status();

    if (state == ACCOUNT_CONFIGURED)
        return ACCOUNT_ALREADY_EXISTS;

    if (state == ACCOUNT_INVALID)
        return ACCOUNT_STORAGE_ERROR;

    if (!account_valid_name(name))
        return ACCOUNT_BAD_NAME;

    if (!valid_password(password))
        return ACCOUNT_BAD_PASSWORD;

    uint8_t record[RECORD_SIZE];
    uint8_t check[RECORD_SIZE];

    crypto_wipe(record, sizeof(record));

    for (unsigned i = 0; i < 8; ++i)
        record[i] = magic[i];

    for (unsigned i = 0; name[i]; ++i)
        record[NAME_OFFSET + i] = (uint8_t)name[i];

    enum account_result result =
        ACCOUNT_STORAGE_ERROR;

    if (!crypto_random_salt(record + 8)) {
        result = ACCOUNT_NO_ENTROPY;
    } else if (
        crypto_derive(
            password,
            record + 8,
            record + 24
        ) &&
        nullfs_create_entry(
            ACCOUNT_PATH,
            NULLFS_FILE,
            0
        ) &&
        nullfs_write_file(
            ACCOUNT_PATH,
            record,
            sizeof(record)
        ) &&
        load(check) == ACCOUNT_CONFIGURED &&
        crypto_equal(
            record,
            check,
            sizeof(record)
        )
    ) {
        result = ACCOUNT_OK;
    }

    crypto_wipe(record, sizeof(record));
    crypto_wipe(check, sizeof(check));

    return result;
}

bool account_authenticate_root(
    const char *name,
    const char *password
)
{
    uint8_t record[RECORD_SIZE];
    uint8_t hash[CRYPTO_HASH_SIZE];

    bool ok =
        account_valid_name(name) &&
        valid_password(password) &&
        load(record) == ACCOUNT_CONFIGURED &&
        equal(
            name,
            (const char *)(record + NAME_OFFSET)
        ) &&
        crypto_derive(
            password,
            record + 8,
            hash
        ) &&
        crypto_equal(
            hash,
            record + 24,
            sizeof(hash)
        );

    crypto_wipe(record, sizeof(record));
    crypto_wipe(hash, sizeof(hash));

    return ok;
}

enum account_result account_update_root(
    const char *name,
    const char *current_password,
    const char *new_name,
    const char *new_password
)
{
    if (!account_valid_name(new_name))
        return ACCOUNT_BAD_NAME;

    if (!valid_password(new_password))
        return ACCOUNT_BAD_PASSWORD;

    if (account_status() != ACCOUNT_CONFIGURED)
        return ACCOUNT_STORAGE_ERROR;

    if (!account_authenticate_root(
        name,
        current_password
    )) {
        return ACCOUNT_AUTH_FAILED;
    }

    uint8_t record[RECORD_SIZE];
    uint8_t check[RECORD_SIZE];

    crypto_wipe(record, sizeof(record));

    for (unsigned i = 0; i < 8; ++i)
        record[i] = magic[i];

    for (unsigned i = 0; new_name[i]; ++i) {
        record[NAME_OFFSET + i] =
            (uint8_t)new_name[i];
    }

    enum account_result result =
        ACCOUNT_STORAGE_ERROR;

    if (!crypto_random_salt(record + 8)) {
        result = ACCOUNT_NO_ENTROPY;

    } else if (
        crypto_derive(
            new_password,
            record + 8,
            record + 24
        ) &&
        nullfs_write_file(
            ACCOUNT_PATH,
            record,
            sizeof(record)
        ) &&
        load(check) == ACCOUNT_CONFIGURED &&
        crypto_equal(
            record,
            check,
            sizeof(record)
        )
    ) {
        result = ACCOUNT_OK;
    }

    crypto_wipe(record, sizeof(record));
    crypto_wipe(check, sizeof(check));

    return result;
}
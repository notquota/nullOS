#ifndef NULLOS_IDENTITY_H
#define NULLOS_IDENTITY_H
#include "account.h"
#include <stdint.h>
#define IDENTITY_PATH "/etc/.identities"
#define IDENTITY_CAP 48u
#define EXTRA_GROUPS 8u
struct identity_record {
    char name[ACCOUNT_NAME_MAX+1], home[ACCOUNT_NAME_MAX+1];
    uint16_t id, gid, extra[EXTRA_GROUPS];
    bool locked, has_password, sudo_allowed;
};
enum identity_result {
    ID_OK, ID_INVALID, ID_EXISTS, ID_FULL, ID_GROUP_MISSING,
    ID_DAMAGED, ID_IO, ID_BUSY, ID_HOME, ID_ENTROPY, ID_LOCKED, ID_UNKNOWN
};
enum identity_result identity_register(const char *,const char *);
enum identity_result identity_load(void);
unsigned identity_count(bool group);
const struct identity_record *identity_at(bool group,unsigned i);
const struct identity_record *identity_find(bool group,const char *name);
enum identity_result identity_add(bool group,const char *name,const char *primary);
bool identity_root_rename_ok(const char *name);
bool identity_member(const struct identity_record *user,unsigned gid);
enum identity_result identity_edit(bool group,const char *name,const char *action,const char *value);
enum identity_result identity_password(const char *name,const char *password);
bool identity_verify(const char *,const char *);
enum identity_result identity_grant(const char *,bool);
#endif

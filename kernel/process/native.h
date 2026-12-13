#ifndef NATIVE89_H
#define NATIVE89_H
#include "user_task.h"
#define INPUT89 (USER_BASE+UINT64_C(0x5000000))
#define LIB89 (USER_BASE+UINT64_C(0x2000000))
#define INPUT_MAX89 (1024u*1024u)
#define ARGS89 12
#define OUT9 16384u
struct io9 {
    unsigned size;
    uint8_t data[OUT9];
    bool dirty;
};
struct args89 {
    unsigned count;
    const char *argv[ARGS89];
    const char *file;
    const void *bytes;
    unsigned size;
    bool compat813,tty;
    struct io9 *out;
    int (*getkey)(void);
    void (*terminal)(char);

};
struct info89 {
    uint64_t entry;
    unsigned imports;
    bool dynamic;
};
/* Null backend = inspect and validate only. Boot kernel, serialized launches. */
bool linux813(const void *,size_t,const struct user_backend *,void *,struct info89 *);
bool native89(const void *,size_t,const struct user_backend *,void *,struct info89 *);
bool stack89(const struct args89 *,const struct user_backend *,void *,uint64_t *);
bool spawn89(const void *,size_t,const struct args89 *,uint64_t *);
#endif

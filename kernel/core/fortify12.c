#include <stddef.h>
#include "../arch/x86_64/exceptions.h"

void *memcpy(void *, const void *, size_t);
void *memmove(void *, const void *, size_t);
void *memset(void *, int, size_t);

void *__memcpy_chk(
    void *dst,
    const void *src,
    size_t n,
    size_t cap
)
{
    if (n > cap)
        kernel_panic("memcpy: destination too small");

    return memcpy(dst, src, n);
}

void *__memmove_chk(
    void *dst,
    const void *src,
    size_t n,
    size_t cap
)
{
    if (n > cap)
        kernel_panic("memmove: destination too small");

    return memmove(dst, src, n);
}

void *__memset_chk(
    void *dst,
    int value,
    size_t n,
    size_t cap
)
{
    if (n > cap)
        kernel_panic("memset: destination too small");

    return memset(dst, value, n);
}

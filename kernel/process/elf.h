#ifndef NULLOS_ELF_H
#define NULLOS_ELF_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define USER_BASE UINT64_C(0x0000008000400000)
#define USER_TOP  UINT64_C(0x0000008040000000)

#define USER_STACK_SIZE UINT64_C(0x10000)

#define USER_STACK_BASE \
    (USER_TOP - USER_STACK_SIZE)

#define USER_IMAGE_END \
    (USER_STACK_BASE - UINT64_C(4096))

#define USER_PAGE UINT64_C(4096)

#define ELF_SEGMENTS_MAX 32u
#define ELF_IMAGE_MAX (16u * 1024u * 1024u)

enum user_perm {
    USER_R = 1,
    USER_W = 2,
    USER_X = 4
};

struct elf_segment {
    uint64_t address;
    uint64_t offset;

    uint64_t file_size;
    uint64_t memory_size;

    uint64_t page_base;
    uint64_t page_size;

    unsigned permissions;
};

struct elf_plan {
    uint64_t entry;

    size_t count;

    struct elf_segment segments[ELF_SEGMENTS_MAX];
};

bool elf_parse(
    const void *image,
    size_t size,
    struct elf_plan *out
);

bool elf_parse_pie(const void *,size_t,struct elf_plan *,uint64_t,bool);
#endif
#include "elf.h"

static uint64_t le(
    const unsigned char *p,
    unsigned n
)
{
    uint64_t value = 0;

    for (unsigned i = 0; i < n; i++)
        value |= (uint64_t)p[i] << (i * 8);

    return value;
}

static bool range(
    uint64_t offset,
    uint64_t count,
    uint64_t size
)
{
    return offset <= size &&
           count <= size - offset;
}

bool elf_parse(
    const void *image,
    size_t size,
    struct elf_plan *out
)
{
    const unsigned char *p = image;

    if (!p || !out ||
        size < 64 ||
        size > ELF_IMAGE_MAX) {
        return false;
    }

    /*
     * Validate ELF64 little-endian x86-64.
     */
    if (p[0] != 0x7f ||
        p[1] != 'E' ||
        p[2] != 'L' ||
        p[3] != 'F' ||
        p[4] != 2 ||
        p[5] != 1 ||
        p[6] != 1 ||
        le(p + 16, 2) != 2 ||
        le(p + 18, 2) != 62 ||
        le(p + 20, 4) != 1 ||
        le(p + 52, 2) != 64 ||
        le(p + 54, 2) != 56) {

        return false;
    }

    uint64_t entry = le(p + 24, 8);
    uint64_t phoff = le(p + 32, 8);

    unsigned phnum = (unsigned)le(p + 56, 2);

    if (!phnum ||
        phnum > ELF_SEGMENTS_MAX ||
        !range(phoff, (uint64_t)phnum * 56, size)) {
        return false;
    }

    out->count = 0;
    out->entry = entry;

    bool entry_ok = false;

    uint64_t total = 0;

    for (unsigned i = 0; i < phnum; i++) {
        const unsigned char *h =
            p + phoff + i * 56;

        uint64_t type = le(h, 4);

        /*
         * Dynamic libraries, interpreters and
         * TLS are not supported yet.
         */
        if (type == 2 || type == 3 || type == 7)
            return false;

        if (type != 1)
            continue;

        uint64_t flags = le(h + 4, 4);
        uint64_t off = le(h + 8, 8);
        uint64_t va = le(h + 16, 8);

        uint64_t filesz = le(h + 32, 8);
        uint64_t memsz = le(h + 40, 8);
        uint64_t align = le(h + 48, 8);

        if (!memsz) {
            if (filesz)
                return false;

            continue;
        }

        /*
         * Validate sizes, permissions,
         * alignment and address boundaries.
         */
        if (flags & ~UINT64_C(7) ||
            !(flags & 4) ||
            ((flags & 3) == 3) ||
            filesz > memsz ||
            !range(off, filesz, size) ||
            va < USER_BASE ||
            va >= USER_IMAGE_END ||
            memsz > USER_IMAGE_END - va ||
            (align > 1 &&
                ((align & (align - 1)) ||
                ((va ^ off) & (align - 1))))) {

            return false;
        }

        uint64_t start =
            va & ~(USER_PAGE - 1);

        uint64_t end =
            (va + memsz + USER_PAGE - 1)
            & ~(USER_PAGE - 1);

        uint64_t length = end - start;

        if (length > ELF_IMAGE_MAX - total)
            return false;

        total += length;

        /*
         * Prevent overlapping page mappings.
         */
        for (size_t j = 0; j < out->count; j++) {
            const struct elf_segment *s =
                &out->segments[j];

            if (start < s->page_base + s->page_size &&
                s->page_base < end) {

                return false;
            }
        }

        unsigned permissions = USER_R;

        if (flags & 2)
            permissions |= USER_W;

        if (flags & 1)
            permissions |= USER_X;

        out->segments[out->count++] =
            (struct elf_segment){
                va,
                off,
                filesz,
                memsz,
                start,
                length,
                permissions
            };

        /*
         * Entry point must reference executable
         * bytes contained in the actual file.
         */
        if ((permissions & USER_X) &&
            entry >= va &&
            entry - va < filesz) {

            entry_ok = true;
        }
    }

    return out->count && entry_ok;
}
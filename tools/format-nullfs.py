import os
import struct
import sys
import zlib


BLOCK = 4096

BASE = 64 * 1024 * 1024

path = sys.argv[1]


with open(path, "r+b") as disk:

    size = os.fstat(disk.fileno()).st_size

    if size > 1024 * 1024 * 1024:
        raise SystemExit("Disk exceeds 1 GiB")

    if size % BLOCK:
        raise SystemExit("Invalid disk alignment")

    blocks = (size - BASE) // BLOCK

    if blocks <= 0:
        raise SystemExit(
            "Disk must exceed 64 MiB"
        )

    # Calculate allocation bitmap size.

    bitmap_blocks = (
        blocks + BLOCK * 8 - 1
    ) // (BLOCK * 8)

    root = 1 + bitmap_blocks

    first = root + 1

    if first >= blocks:
        raise SystemExit(
            "Insufficient filesystem space"
        )

    # Do not overwrite an existing filesystem.

    disk.seek(BASE)

    if any(disk.read(first * BLOCK)):
        raise SystemExit(
            "Refusing to format nonempty metadata"
        )

    # Construct NullFS superblock.

    header = struct.pack(
        "<8s7I",
        b"NULLFS01",
        1,
        BLOCK,
        blocks,
        1,
        bitmap_blocks,
        root,
        first
    )

    checksum = struct.pack(
        "<I",
        zlib.crc32(header)
    )

    superblock = (
        header + checksum
    ).ljust(BLOCK, b"\0")

    # Construct allocation bitmap.

    bitmap = bytearray(
        bitmap_blocks * BLOCK
    )

    for index in range(len(bitmap) * 8):

        if index < first or index >= blocks:

            bitmap[index // 8] |= (
                1 << (index % 8)
            )

    # Construct empty root directory.

    rootblock = struct.pack(
        "<8sII",
        b"NFSROOT1",
        1,
        0
    ).ljust(BLOCK, b"\0")

    # Write filesystem metadata.

    disk.seek(BASE)

    disk.write(superblock)

    disk.write(bitmap)

    disk.write(rootblock)


print("Initialized NullFS filesystem.")
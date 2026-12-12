import argparse
import os
import stat
import struct
import zlib

SECTOR_SIZE = 512
BLOCK_SIZE = 4096

FS_START = 64 * 1024 * 1024
DISK_LIMIT = 1024 * 1024 * 1024

BITS_PER_BLOCK = BLOCK_SIZE * 8


def format_image(path):
    with open(path, "r+b") as disk:
        info = os.fstat(disk.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise ValueError(
                "Expected a regular raw image file"
            )

        size = info.st_size

        if not FS_START < size <= DISK_LIMIT:
            raise ValueError(
                "Invalid NullOS disk capacity"
            )

        if size % SECTOR_SIZE:
            raise ValueError(
                "Invalid sector alignment"
            )

        # Verify the BIOS boot signature.
        disk.seek(510)

        if disk.read(2) != b"\x55\xaa":
            raise ValueError(
                "Invalid BIOS boot sector"
            )

        # Check for the NullOS kernel header.
        disk.seek(16 * 1024 * 1024)

        if disk.read(4) != b"NSK1":
            raise ValueError(
                "No NullOS kernel header"
            )

        # Reject an existing filesystem header.
        disk.seek(FS_START)

        if disk.read(BLOCK_SIZE) != bytes(BLOCK_SIZE):
            raise ValueError(
                "Filesystem header area is not empty"
            )

        blocks = (size - FS_START) // BLOCK_SIZE

        bitmap_blocks = (
            blocks + BITS_PER_BLOCK - 1
        ) // BITS_PER_BLOCK

        root = 1 + bitmap_blocks

        first_data = root + 1

        if first_data >= blocks:
            raise ValueError(
                "Insufficient filesystem space"
            )

        # Construct the block allocation bitmap.
        bitmap = bytearray(
            bitmap_blocks * BLOCK_SIZE
        )

        # Mark reserved filesystem metadata blocks.
        for index in range(first_data):
            bitmap[index // 8] |= 1 << (index % 8)

        # Mark bits beyond the volume capacity as unavailable.
        for index in range(blocks, len(bitmap) * 8):
            bitmap[index // 8] |= 1 << (index % 8)

        # Construct the empty root directory.
        root_block = struct.pack(
            "<8sII",
            b"NFSROOT1",
            1,
            0
        )

        # Construct the filesystem superblock.
        header = struct.pack(
            "<8s7I",
            b"NULLFS01",
            1,
            BLOCK_SIZE,
            blocks,
            1,
            bitmap_blocks,
            root,
            first_data
        )

        header += struct.pack(
            "<I",
            zlib.crc32(header)
        )

        # Write allocation metadata and the root directory.
        disk.seek(FS_START + BLOCK_SIZE)
        disk.write(bitmap)

        disk.seek(FS_START + root * BLOCK_SIZE)
        disk.write(
            root_block.ljust(BLOCK_SIZE, b"\0")
        )

        disk.flush()
        os.fsync(disk.fileno())

        # Commit the superblock last.
        disk.seek(FS_START)
        disk.write(
            header.ljust(BLOCK_SIZE, b"\0")
        )

        disk.flush()
        os.fsync(disk.fileno())

    print(
        f"NullFS v1: {blocks} blocks, "
        f"{blocks - first_data} free"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Format a new NullOS raw image"
    )

    parser.add_argument("image")

    args = parser.parse_args()

    try:
        format_image(args.image)
    except (OSError, ValueError) as error:
        parser.exit(
            1,
            f"mknullfs: {error}\n"
        )
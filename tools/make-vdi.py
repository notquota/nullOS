#!/usr/bin/env python3

from pathlib import Path

import os
import struct
import sys
import tempfile
import uuid
import zlib


# ==================================================
# NullOS disk configuration
# ==================================================

MIB = 1024 * 1024

FS = 64 * MIB

BLOCK = 4096

FREE = 0xffffffff

VDI_SIGNATURE = 0xBEDA107F

VDI_VERSION = 0x00010001

VDI_HEADER_SIZE = 400

VDI_DYNAMIC = 1


# ==================================================
# Validation utilities
# ==================================================

def check(condition, message):

    if not condition:
        raise SystemExit(
            "[FAILED] " + message
        )


def read_at(file, offset, count):

    file.seek(offset)

    data = file.read(count)

    check(
        len(data) == count,
        "Unexpected end of disk"
    )

    return data


# ==================================================
# NullFS initialization
# ==================================================

def initialize_nullfs(file, size):

    print("[ BUILD ] Initializing NullFS")

    # Never format a nonempty filesystem region.

    file.seek(FS)

    for chunk in iter(
        lambda: file.read(MIB),
        b""
    ):

        check(
            chunk == bytes(len(chunk)),
            "Refusing to format nonempty disk"
        )


    blocks = (size - FS) // BLOCK

    bitmap_blocks = (
        blocks + 32767
    ) // 32768

    root = 1 + bitmap_blocks

    first = root + 1


    check(
        first < blocks,
        "Disk too small for NullFS"
    )


    # Generate the filesystem superblock.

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


    checksum = zlib.crc32(header)

    header += struct.pack(
        "<I",
        checksum
    )


    # Generate allocation bitmap.

    bitmap = bytearray(
        bitmap_blocks * BLOCK
    )


    # Reserve filesystem metadata.

    for index in range(first):

        bitmap[index // 8] |= (
            1 << (index % 8)
        )


    # Mark nonexistent blocks as unavailable.

    for index in range(
        blocks,
        len(bitmap) * 8
    ):

        bitmap[index // 8] |= (
            1 << (index % 8)
        )


    # Generate root directory.

    root_directory = struct.pack(

        "<8sII",

        b"NFSROOT1",

        1,

        0
    )


    # Write filesystem structures.

    file.seek(FS)

    file.write(
        header.ljust(BLOCK, b"\0")
    )

    file.write(bitmap)

    file.write(
        root_directory.ljust(
            BLOCK,
            b"\0"
        )
    )

    file.flush()

    print("[ OK ] NullFS formatted")


# ==================================================
# Validate source disk
# ==================================================

def prepare_disk(raw):

    check(
        raw.is_file(),
        "Raw disk does not exist"
    )

    size = raw.stat().st_size


    check(
        size > FS and size % MIB == 0,
        "Invalid raw disk size"
    )


    with raw.open("r+b") as file:

        check(

            read_at(
                file,
                510,
                2
            ) == b"\x55\xaa",

            "Missing boot signature"
        )


        print("[ OK ] Boot signature")


        header = read_at(
            file,
            FS,
            BLOCK
        )


        # Initialize only an entirely empty
        # filesystem region.

        if header == bytes(BLOCK):

            initialize_nullfs(
                file,
                size
            )


        header = read_at(
            file,
            FS,
            BLOCK
        )


        check(

            header[:8] == b"NULLFS01",

            "Invalid NullFS signature"
        )


        (
            version,
            block_size,
            blocks,
            bitmap_start,
            bitmap_blocks,
            root,
            first_data,
            checksum

        ) = struct.unpack_from(

            "<8I",

            header,

            8
        )


        check(

            version == 1

            and block_size == BLOCK

            and checksum ==
                zlib.crc32(header[:36]),

            "Invalid NullFS header or checksum"
        )


        print("[ OK ] NullFS superblock")


        check(

            0 < blocks <=
                (size - FS) // BLOCK

            and bitmap_blocks ==
                (blocks + 32767) // 32768

            and bitmap_start == 1

            and root == 1 + bitmap_blocks

            and first_data == root + 1

            and first_data < blocks,

            "Invalid NullFS layout"
        )


        print("[ OK ] NullFS metadata layout")


        bitmap = read_at(

            file,

            FS + BLOCK,

            bitmap_blocks * BLOCK
        )


        check(

            all(

                bitmap[index // 8] &
                    (1 << (index % 8))

                for index in range(first_data)
            ),

            "Unreserved metadata blocks"
        )


        check(

            all(

                bitmap[index // 8] &
                    (1 << (index % 8))

                for index in range(
                    blocks,
                    len(bitmap) * 8
                )
            ),

            "Unreserved out-of-range blocks"
        )


        print("[ OK ] Allocation bitmap")


        expected_root = struct.pack(

            "<8sII",

            b"NFSROOT1",

            1,

            0
        )


        check(

            read_at(

                file,

                FS + root * BLOCK,

                16

            ) == expected_root,

            "Invalid NullFS root directory"
        )


        print("[ OK ] Root directory")


    print("[ OK ] NullFS verification completed")

    return size


# ==================================================
# Generate VirtualBox VDI
# ==================================================

def convert_to_vdi(raw, target, size):

    print("[ BUILD ] Generating dynamic VDI")


    block_count = size // MIB

    table_offset = 512

    data_offset = (

        (
            table_offset +
            block_count * 4 +
            MIB - 1
        ) // MIB

    ) * MIB


    table = [FREE] * block_count

    zero = bytes(MIB)

    allocated = 0


    check(

        not target.exists(),

        "VDI already exists"
    )


    fd, temporary = tempfile.mkstemp(

        dir=target.parent,

        prefix=".nullos-",

        suffix=".tmp"
    )


    try:

        with (

            os.fdopen(fd, "w+b") as output,

            raw.open("rb") as source

        ):


            # Reserve space for VDI metadata.

            output.seek(data_offset)


            # Only store nonempty disk blocks.

            for index in range(block_count):

                data = source.read(MIB)

                check(

                    len(data) == MIB,

                    "Incomplete raw disk"
                )


                if data != zero:

                    table[index] = allocated

                    output.write(data)

                    allocated += 1


            # Construct VDI header.

            header = bytearray(512)


            banner = (
                b"<<< Oracle VM VirtualBox "
                b"Disk Image >>>\n"
            )

            header[:len(banner)] = banner


            struct.pack_into(

                "<5I",

                header,

                64,

                VDI_SIGNATURE,

                VDI_VERSION,

                VDI_HEADER_SIZE,

                VDI_DYNAMIC,

                0
            )


            # Image description.

            comment = b"NullOS native boot disk"

            header[
                84:84 + len(comment)
            ] = comment


            # Block map and data offsets.

            struct.pack_into(

                "<2I",

                header,

                340,

                table_offset,

                data_offset
            )


            # Legacy disk geometry.

            struct.pack_into(

                "<4I",

                header,

                348,

                0,

                0,

                0,

                512
            )


            # Disk capacity and block information.

            struct.pack_into(

                "<Q4I",

                header,

                368,

                size,

                MIB,

                0,

                block_count,

                allocated
            )


            # Generate unique image identifiers.

            header[392:408] = (
                uuid.uuid4().bytes_le
            )

            header[408:424] = (
                uuid.uuid4().bytes_le
            )


            # Logical geometry.
            # VirtualBox determines CHS automatically.

            struct.pack_into(

                "<4I",

                header,

                456,

                0,

                0,

                0,

                512
            )


            # Save the header.

            output.seek(0)

            output.write(header)


            # Save the block allocation table.

            output.seek(table_offset)

            output.write(

                struct.pack(

                    f"<{block_count}I",

                    *table
                )
            )


            # Finalize physical image size.

            output.truncate(

                data_offset +
                allocated * MIB
            )

            output.flush()


            # Verify every virtual VDI block against
            # the original raw disk.

            print("[ CHECK ] VDI integrity")


            source.seek(0)

            stored_table = struct.unpack(

                f"<{block_count}I",

                read_at(

                    output,

                    table_offset,

                    block_count * 4
                )
            )


            for slot in stored_table:

                if slot == FREE:

                    data = zero

                else:

                    data = read_at(

                        output,

                        data_offset + slot * MIB,

                        MIB
                    )


                check(

                    data == source.read(MIB),

                    "VDI round-trip verification failed"
                )


            os.fsync(output.fileno())


        # Publish only the verified image.
        # Never overwrite an existing VDI.

        os.link(temporary, target)


    finally:

        os.unlink(temporary)


    print("[ OK ] VDI integrity verified")

    print("[ OK ] Dynamic VDI generated")

    print(
        f"Virtual capacity: "
        f"{size / MIB:.2f} MiB"
    )

    print(
        f"Actual file size: "
        f"{target.stat().st_size / MIB:.2f} MiB"
    )


# ==================================================
# Entry point
# ==================================================

def main():

    if len(sys.argv) != 3:

        sys.exit(

            "Usage: make-vdi.py "
            "<nullos.img> <NullOS.vdi>"
        )


    raw = Path(sys.argv[1])

    target = Path(sys.argv[2])


    check(
        not target.exists(),
        "Target VDI already exists"
    )

    size = prepare_disk(raw)

    convert_to_vdi(

        raw,

        target,

        size
    )


if __name__ == "__main__":

    main()
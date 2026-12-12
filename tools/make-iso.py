#!/usr/bin/env python3

from pathlib import Path
import struct
import sys

BLOCK = 2048

PVD_LBA = 16
BOOT_RECORD_LBA = 17
TERMINATOR_LBA = 18

PATH_L_LBA = 19
PATH_M_LBA = 20

ROOT_LBA = 21
CATALOG_LBA = 22
BOOT_LBA = 23

KERNEL_OFFSET = 16 * 1024 * 1024
KERNEL_MAX = 48 * 1024 * 1024 - 512


def both16(value):
    return (
        struct.pack("<H", value) +
        struct.pack(">H", value)
    )


def both32(value):
    return (
        struct.pack("<I", value) +
        struct.pack(">I", value)
    )


def directory_record(
    lba,
    size,
    name,
    directory=False
):
    length = (
        33 +
        len(name) +
        (len(name) % 2 == 0)
    )

    record = bytearray(length)

    record[0] = length
    record[1] = 0

    record[2:10] = both32(lba)
    record[10:18] = both32(size)

    record[18:25] = bytes([
        126, 12, 8, 0, 0, 0, 0
    ])

    record[25] = 2 if directory else 0

    record[26] = 0
    record[27] = 0

    record[28:32] = both16(1)

    record[32] = len(name)
    record[33:33 + len(name)] = name

    return record


def descriptor(kind):
    data = bytearray(BLOCK)

    data[:7] = (
        bytes([kind]) +
        b"CD001\x01"
    )

    return data


def create_catalog():
    catalog = bytearray(BLOCK)

    # Validation entry.
    catalog[0] = 1
    catalog[1] = 0

    catalog[4:28] = b"NullOS".ljust(
        24, b"\0"
    )

    catalog[30:32] = b"\x55\xaa"

    checksum = (
        -sum(
            struct.unpack(
                "<16H",
                catalog[:32]
            )
        )
    ) & 0xffff

    struct.pack_into(
        "<H",
        catalog,
        28,
        checksum
    )

    # Initial/default boot entry.
    catalog[32] = 0x88

    # No-emulation mode.
    catalog[33] = 0

    # Default load segment: 0x07c0.
    struct.pack_into(
        "<H",
        catalog,
        34,
        0
    )

    # Load four virtual 512-byte sectors.
    struct.pack_into(
        "<H",
        catalog,
        38,
        4
    )

    # Boot image logical block.
    struct.pack_into(
        "<I",
        catalog,
        40,
        BOOT_LBA
    )

    return catalog


def create_pvd(total_blocks):
    pvd = descriptor(1)

    pvd[8:40] = b"NULLOS".ljust(32)
    pvd[40:72] = b"NULLOS".ljust(32)

    pvd[80:88] = both32(total_blocks)

    pvd[120:124] = both16(1)
    pvd[124:128] = both16(1)
    pvd[128:132] = both16(BLOCK)

    pvd[132:140] = both32(10)

    struct.pack_into(
        "<I",
        pvd,
        140,
        PATH_L_LBA
    )

    struct.pack_into(
        ">I",
        pvd,
        148,
        PATH_M_LBA
    )

    pvd[156:190] = directory_record(
        ROOT_LBA,
        BLOCK,
        b"\0",
        True
    )

    pvd[190:813] = b" " * 623

    pvd[318:446] = b"NullOS".ljust(128)
    pvd[446:574] = b"NullOS ISO Builder".ljust(128)
    pvd[574:702] = b"NullOS".ljust(128)

    for offset in (813, 830, 847, 864):
        pvd[offset:offset + 17] = (
            b"0" * 16 + b"\0"
        )

    pvd[881] = 1

    return pvd


def create_boot_record():
    record = descriptor(0)

    record[7:39] = (
        b"EL TORITO SPECIFICATION"
        .ljust(32, b"\0")
    )

    struct.pack_into(
        "<I",
        record,
        71,
        CATALOG_LBA
    )

    return record


def read_kernel(disk):
    with disk.open("rb") as image:
        image.seek(KERNEL_OFFSET)

        header = image.read(16)

        if len(header) != 16:
            sys.exit("Missing kernel header")

        magic, length, checksum, reserved = (
            struct.unpack("<4sIII", header)
        )

        if magic != b"NSK1":
            sys.exit("Invalid kernel signature")

        if reserved != 0:
            sys.exit("Invalid reserved field")

        if not 0 < length <= KERNEL_MAX:
            sys.exit("Invalid kernel length")

        image.seek(KERNEL_OFFSET + 512)

        kernel = image.read(length)

        if len(kernel) != length:
            sys.exit("Incomplete kernel")

        actual = sum(kernel) & 0xffffffff

        if actual != checksum:
            sys.exit("Kernel checksum mismatch")

        return header, kernel


def create_boot_image(
    sector,
    stage2,
    header,
    kernel
):
    first = bytearray(sector.read_bytes())
    second = stage2.read_bytes()

    if len(first) != BLOCK:
        sys.exit("Invalid ISO boot sector size")

    if first[510:512] != b"\x55\xaa":
        sys.exit("Invalid boot signature")

    if not 0 < len(second) <= 8 * BLOCK:
        sys.exit("Invalid stage two size")

    boot = first

    boot += second.ljust(
        8 * BLOCK,
        b"\0"
    )

    boot += header.ljust(
        BLOCK,
        b"\0"
    )

    boot += kernel

    boot += bytes(
        (-len(boot)) % BLOCK
    )

    # Boot information table.
    struct.pack_into(
        "<III",
        boot,
        8,
        PVD_LBA,
        BOOT_LBA,
        len(boot)
    )

    return boot


def create_iso(
    disk,
    sector,
    stage2,
    output
):
    if output.exists():
        sys.exit(
            f"Refusing to overwrite {output}"
        )

    header, kernel = read_kernel(disk)

    boot = create_boot_image(
        sector,
        stage2,
        header,
        kernel
    )

    total_blocks = (
        BOOT_LBA +
        len(boot) // BLOCK
    )

    pvd = create_pvd(total_blocks)

    boot_record = create_boot_record()

    terminator = descriptor(255)

    path_l = struct.pack(
        "<BBIHBB",
        1,
        0,
        ROOT_LBA,
        1,
        0,
        0
    )

    path_m = struct.pack(
        ">BBIHBB",
        1,
        0,
        ROOT_LBA,
        1,
        0,
        0
    )

    directory = (
        directory_record(
            ROOT_LBA,
            BLOCK,
            b"\0",
            True
        ) +
        directory_record(
            ROOT_LBA,
            BLOCK,
            b"\1",
            True
        ) +
        directory_record(
            CATALOG_LBA,
            BLOCK,
            b"BOOT.CAT;1"
        ) +
        directory_record(
            BOOT_LBA,
            len(boot),
            b"NULLOS.BIN;1"
        )
    )

    catalog = create_catalog()

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with output.open("xb") as image:

        # ISO 9660 system area.
        image.write(bytes(16 * BLOCK))

        for block in (
            pvd,
            boot_record,
            terminator,
            path_l,
            path_m,
            directory,
            catalog
        ):
            image.write(
                block.ljust(BLOCK, b"\0")
            )

        image.write(boot)

    print(
        f"ISO size: "
        f"{total_blocks * BLOCK:,} bytes"
    )

    print(
        f"Kernel size: "
        f"{len(kernel):,} bytes"
    )


def main():
    if len(sys.argv) != 5:
        sys.exit(
            "Usage: make-iso.py "
            "<disk> <sector> <stage2> <output>"
        )

    disk, sector, stage2, output = map(
        Path,
        sys.argv[1:]
    )

    create_iso(
        disk,
        sector,
        stage2,
        output
    )


if __name__ == "__main__":
    main()
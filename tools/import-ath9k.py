import re
import subprocess
import sys

from pathlib import Path

if len(sys.argv) != 2:
    raise SystemExit(
        "Usage: python3 tools/import-ath9k.py IPXE_DIRECTORY"
    )

repo = Path(sys.argv[1])

source = (
    repo
    / "src"
    / "drivers"
    / "net"
    / "ath"
    / "ath9k"
    / "ath9k.c"
)

if not source.is_file():
    raise SystemExit("ath9k.c not found")

src = source.read_text()

revision = subprocess.check_output(
    [
        "git",
        "-C",
        str(repo),
        "rev-parse",
        "HEAD"
    ],
    text=True
).strip()

header = re.search(
    r"/\*.*?\*/",
    src,
    re.S
)

ids = re.findall(
    r'PCI_ROM\s*\(\s*(0x168[cC])'
    r'\s*,\s*(0x[\da-fA-F]+)'
    r'\s*,\s*"([A-Za-z0-9_-]+)"',
    src
)

if (
    not ids
    or not header
    or "opyright" not in header[0]
):
    raise SystemExit(
        "Check upstream ath9k.c format."
    )

lines = [
    header[0],
    "/*",
    " * Modified for NullOS.",
    " * PCI identification table only.",
    " * Source: https://github.com/ipxe/ipxe",
    f" * Revision: {revision}",
    " */"
]

for vendor, device, name in sorted(set(ids)):

    key = (
        (int(device, 16) << 16)
        | int(vendor, 16)
    )

    lines.append(
        f'case 0x{key:08x}u: '
        f'return "ath9k: {name} (ID only)";'
    )

output = Path(
    "kernel/drivers/ath_ids.inc"
)

output.write_text(
    "\n".join(lines) + "\n"
)

print("[ OK ] Imported Wi-Fi device IDs:", len(ids))
print("[ OK ] Revision:", revision)
print("[ OK ] Generated:", output)
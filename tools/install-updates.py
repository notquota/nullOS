#!/usr/bin/env python3
"""Apply the current NullOS command changes and build a signed ISO."""

from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
SIGNING_KEY_FILE = Path.home() / ".config/nullos/release713.pem"
SERIAL = "14"  # Change to a new release serial before building.

ACCESS = ROOT / "kernel/shell/access.inc"
COMMANDS = ROOT / "kernel/shell/commands.c"
UPDATES = ROOT / "kernel/updates"

OLD_HELP = (
    'print_line(c,"Allowed with sudo: id whoami ls cat stat df drivers mkdir touch");\n'
    '        print_line(c,"Example: sudo df");'
)
NEW_HELP = (
    'print_line(c,"Allowed with sudo: any shell command (subject to root protections).");\n'
    '        print_line(c,"Example: sudo ast update");'
)

OLD_ALLOWLIST = """    (void)split(arg);
    if(!equal(arg,"id")&&!equal(arg,"whoami")&&!equal(arg,"ls")&&
       !equal(arg,"cat")&&!equal(arg,"stat")&&!equal(arg,"df")&&
       !equal(arg,"drivers")&&!equal(arg,"mkdir")&&!equal(arg,"touch")) goto denied;"""
NEW_ALLOWLIST = (
    '    if(!*arg || equal(arg,"sudo") || equal(arg,"sudo -l")) goto denied;'
)


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if old in text:
        if text.count(old) != 1:
            raise RuntimeError(f"{label}: expected one matching block")
        return text.replace(old, new, 1)
    if new in text:
        print(f"[ OK ] {label} already installed")
        return text
    raise RuntimeError(f"{label}: source differs; stopped without changing it")


def main() -> int:
    if not ACCESS.is_file() or not COMMANDS.is_file():
        raise RuntimeError("Run this script from the NullOS repository's tools/ folder")

    source = ACCESS.read_text()
    source = replace_once(source, OLD_HELP, NEW_HELP, "sudo help")
    source = replace_once(source, OLD_ALLOWLIST, NEW_ALLOWLIST, "sudo commands")

    if not re.search(r'equal\(cmd,\s*"rm"\)', COMMANDS.read_text()):
        raise RuntimeError("rm was not found in commands.c; stopped")

    ACCESS.write_text(source)
    UPDATES.mkdir(parents=True, exist_ok=True)
    print("[ OK ] sudo accepts shell commands; rm is present")
    print("[ OK ] kernel/updates exists")

    subprocess.run(
    ["git", "diff", "--check", "--", "kernel/shell/access.inc"],
    cwd=ROOT,
    check=True,
)
    subprocess.run([sys.executable, "tools/test-10.py"], cwd=ROOT, check=True)

    if not SIGNING_KEY_FILE.is_file():
        print(f"[ STOP ] Signing key file missing: {SIGNING_KEY_FILE}")
        print("Set SIGNING_KEY_FILE to your existing local key path, then rerun.")
        return 1

    subprocess.run(
        ["bash", "tools/build-13.sh", SERIAL],
        cwd=ROOT,
        check=True,
    )
    print(f"[ OK ] Build finished for release serial {SERIAL}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"[ FAILED ] {exc}", file=sys.stderr)
        raise SystemExit(1)
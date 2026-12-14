# NullOS 10.0 — AST update

Start with the Chapter 9.8 source tree. Run on x86-64 Linux from the repo root.
Keep the original signing key private, and use your own firmware. Use a fresh
release number above the highest catalog serial you have published or accepted.
Replace 10 in the release-number positions below if necessary.

    python3 tools/nullos-10.py --check
    python3 tools/nullos-10.py
    bash tools/build-10.sh 10
    python3 tools/branch10.py build-10-10/NullPackages.bundle

The last command verifies the bundle locally. It does not push.
The installer stages the same tests when installing, so --check is optional.
No code changes are made to GitHub by the installer. Commit your source changes
separately. Restore unedited sources using the printed --undo command. A source
rollback does not roll back a disk, accepted release number or VM.

## First boot

Take a VirtualBox snapshot. Shut down, keep your VDI and Chapter 9 NAT localhost
setting. Replace the optical ISO once with NullOS-10.0.iso. Put NullRepo-10.py,
NullPackages.bundle and the ISO from build-10-10 together in a Windows folder.
Stop the old relay, then start your locally built helper in PowerShell:

    git --version
    py -3 .\NullRepo-10.py serve --git-bundle .\NullPackages.bundle

Keep this terminal open. You can append --nano for the existing paired editor.
For GitHub mode see below. Do not open port 4713 to other hosts. A different or
older helper does not implement the new protocol.

At an authenticated root shell:

    ast version
    ast net test
    ast update --plan
    ast update
    ast verify gitmini
    ast verify posix9
    ast update

Connected root login tries to install or refresh gitmini and its dependencies
from the signed catalog. It is not a native upstream Git installation. Skip
when offline or when a password change is mandatory; use ast update after DHCP.
This login check may advance the catalog even if you only plan to preview
other packages. A failed check does not block access to the shell.

## Status display and behavior

The initial Git refresh has unknown size. After obtaining signed manifests,
the screen lists every package payload path being written plus receipts,
manifests, catalogs, and any host ISO change. The top progress row measures
verified uncompressed payload bytes received by NullOS from the relay. It is
not the Git server's wire percentage. The second row measures 256 KiB writes of
the new image to a separate host file and reaches 100% only after readback and
publication. Small packages can finish in a single jump. Scroll back for long
lists. Local mode shows the bundle name, not a made-up GitHub URL.

The relay never changes a mounted ISO. If the signed ISO matches the original
host file it is skipped. Otherwise check NullOS-staged next to the helper for
a SHA-256-named .iso. This needs a writable folder with hard links, e.g. NTFS.
The SHA-256 and ISO magic are checked, not bootability. This release does not
modify the bootloader or boot from the VDI. To run a new kernel, attach the
new verified ISO and reboot. An ISO can remain staged if a later guest step fails.

ast update installs new signed NPKG v2 apps and updates older ones including
dependencies. Raw files and v1 packages are not auto-installed. Packages not
in the catalog stay installed. No removal of a previously installed payload
path is accepted. Unexpected or modified package files abort the update;
keep personal data outside /apps. New revisions stage entire package directories,
so unchanged payloads can be rewritten. Superseded copies and temporary files
are cleaned up after success. This policy applies to ast update, not explicit
ast remove or ast upgrade NAME. The transaction can roll back detected errors;
it is not a power-loss journal. Never interrupt an update. If an index or
rollback warning appears, preserve your VDI and inspect previous or staged
files before trying again. Use ast update --index for the old catalog-only
operation without initiating Git fetch. --plan refreshes the host cache and
previews guest changes without installing packages or writing an ISO.

## GitHub mode (optional, public)

notquota/nullOS main contains source, not installer artifacts. The uploader
uses a separate nullos-releases branch. Verify that all packages, embedded
firmware and ISO contents are appropriate to publish publicly. Use only your
own trusted builds. The following opt-in command publishes a real branch:

    python3 tools/branch10.py build-10-10/NullPackages.bundle --push

It checks the catalog signature, all payloads, expected file list and ISO,
then uses a normal non-force push. It does not push source code or change
main. Requires GitHub write access. Run on Windows instead of bundle mode:

    py -3 .\NullRepo-10.py serve --git-url https://github.com/notquota/nullOS.git --branch nullos-releases

Git traffic is between the host helper and GitHub. The guest independently
checks signed manifests and file hashes. Only use a trusted public release repo.

## Repeat without remounting for app-only releases

    bash tools/release-10.sh 11 build-10-10/NullOS-10.0.iso

Pass any additional .npkg files after the ISO (or after the serial for a full
build), including their dependencies. Supply packages you want to keep listed.
Use a new serial for every publication. Do not reissue a different binary at
the same app revision. For local testing, download the new bundle completely,
then replace only NullPackages.bundle on Windows. Keep the original helper
running. For GitHub mode publish the new bundle to the same release branch:

    python3 tools/branch10.py build-10-11/NullPackages.bundle --push

Then in NullOS:

    ast update --plan
    ast update

Guest apps run the new version on the next launch. No ISO swap, VM reboot,
or new Python helper is needed for these user-space package updates.

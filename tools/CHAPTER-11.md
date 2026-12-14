# NullOS 11.0 — boot from the VDI

Chapter 11 adds a BIOS disk loader and two signed system slots. The ISO is
still the release artifact and a recovery option. It does **not** have to
stay mounted. A changed kernel needs a reboot, not a VirtualBox media swap.

## 1. Build in Codespaces

Start with your working Chapter 10.0 tree. Put nullos-11.py in tools/.
Use your existing private signing key and firmware. Never upload the private
key. Use a fresh serial greater than the highest release you've signed or
installed; 11 and 12 are examples. Don't reuse a serial for different content.

    cd /workspaces/nullOS
    python3 tools/nullos-11.py --check
    python3 tools/nullos-11.py
    bash tools/build-11.sh 11
    python3 tools/branch10.py build-11-11/NullPackages.bundle

The last command only verifies the release locally. Use --test on the installer
to rerun tests. To restore unedited sources, use the exact --undo command
it prints. Undo does not touch releases, disks or installed apps.

Copy these files from build-11-11 to one new Windows folder:

- NullOS-11.0.iso — recovery ISO, also used by the migration program.
- NullRepo-11.py — updated localhost release helper.
- NullPackages.bundle — signed release data in a Git bundle.
- NullDisk-11.py — only if you want to migrate an offline copy.
- NullOS-11.vdi — only for a **fresh** installation with no previous users.

Keep your original disk and your backup separate. Don't commit generated
release files to main. Only run scripts from your own trusted build.

## 2. Choose one disk

Try the fresh disk in a separate test VM first. To retain your account, files
and settings, follow the migration below instead of adopting the fresh disk.

### Keep your current installation

Fully power off the old VM (not Saved). Make a backup including snapshots.
Use a new working directory on NTFS with enough space for a full raw export,
a temporary raw copy and the new VDI. If you have snapshots, the base VDI
can be stale: use the current attached medium UUID, or export a full clone
of the current state. If unsure, stop and verify which medium is current.
Do not attach any physical drives or use raw device paths.

Run PowerShell from the folder containing your freshly built NullDisk-11.py
and matching NullOS-11.0.iso. Replace the example input path with your
actual offline VDI path or current medium UUID. Do not type the command
with the example path left in place.

    $vb = "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"
    & $vb clonemedium disk "C:\VMs\NullOS\old.vdi" "$PWD\old.raw" --format RAW
    if ($LASTEXITCODE -ne 0) { throw "Export failed" }
    py -3 .\NullDisk-11.py .\old.raw .\NullOS-migrated.vdi

The converter expects a regular RAW file with NullFS at 64 MiB, not a VDI
container or a partitioned disk. It builds a new prefix and copies every byte
from 64 MiB onward, checking SHA-256, the volume layout and the VDI round trip.
The old prefix is **not** copied. Use this only for the project's standard
layout with no other data in that reserved region. Wait for the final VDI
integrity success. If a check fails, keep your old VM; do not format it.

### Fresh install

Use NullOS-11.vdi directly. Configure root on first boot. No old files or
users are present. Don't attach both disks to the same VM.

## 3. VirtualBox and Windows

Use a separate x86-64 test VM with BIOS (EFI off), NX, at least 256 MiB RAM,
a single IDE primary master disk (your new VDI), hard disk first, optical
drive empty. Keep your working Intel PRO/1000 MT Desktop NAT configuration,
cable connected and NAT localhost access enabled. The VM must be off when
changing these settings. Keep the old VM off while testing. Don't delete
the original disk.

Stop the previous release helper. From the Windows release folder:

    git --version
    py -3 .\NullRepo-11.py serve --git-bundle .\NullPackages.bundle

Leave this open. Keep the service local. The guest connects to 10.0.2.2:4713.
The optional --nano flag remains available. If you already publish signed
artifacts to nullos-releases, the alternative command is:

    py -3 .\NullRepo-11.py serve --git-url https://github.com/notquota/nullOS.git --branch nullos-releases

The source branch main isn't a signed release. Use the bundle until you
actually publish a release branch. Pushing a public release can redistribute
embedded firmware; review everything first. Nothing here pushes by default.

## 4. Boot and test a real change

Let the prompt time out. Sign in as root and run:

    ast version
    ast boot status
    ast net test
    ast update --plan
    ast update
    ast boot status

Expect build 11, A running, B empty. Confirm your home files are present if
you migrated. Preview does not install apps or write either slot. A connected
root login checks gitmini, not the kernel. Full updates require ast update.

Build the next signed release in Codespaces:

    bash tools/build-11.sh 12
    python3 tools/branch10.py build-11-12/NullPackages.bundle

A full build stamps the serial into the kernel so this tests a real change.
In bundle mode, download the new bundle completely before replacing **only**
NullPackages.bundle in the Windows folder while the relay is idle. Keep the
Chapter 11 helper, original VDI and recovery ISO. Run in NullOS:

    ast update --plan
    ast update
    ast boot status

Watch for the app file list, download, inactive-slot write and disk readback.
Only after a verified result should you restart the VM, with no media changes.
After restart, ast version should show build 12 and ast boot status should
show B running, A still at 11. For one boot of the previous kernel press A
during the two-second selection prompt. It is not a permanent rollback.

If a transfer fails, check the network and helper, then run ast boot stage to
retry the locally accepted signed catalog, or ast update to refresh first.
A signed release with the same ISO normally skips slot writes. For an app-only
build reuse the exact running ISO, e.g. after build 12:

    bash tools/release-10.sh 13 build-11-12/NullOS-11.0.iso
    python3 tools/branch10.py build-10-13/NullPackages.bundle

Use that bundle with the existing Chapter 11 helper. The old command's output
folder and ISO filename retain Chapter 10 names; the copied ISO bytes are
unchanged. Keep any additional .npkg inputs you want listed in your releases.

## What is and is not protected

- The loader reads both 24 MiB slots before launching the newest valid signed
  catalog. Each slot stores a 1,536-byte header plus the exact ISO (maximum
  25,164,288 bytes before ISO block alignment). A starts at 16 MiB, B at
  40 MiB. NullFS still starts at 64 MiB. Boot reads 48 MiB even if B is empty.
- Signature, SHA-256, ISO layout, kernel entry ABI and checksum are checked.
  This is not hardware Secure Boot: the BIOS loader itself is not authenticated
  and requires a trusted initial VDI. Don't change the signing key in place.
- Disk staging checks the disk marker, running slot and signed image, then
  invalidates the inactive header, writes the payload, flushes, reads back and
  commits its header last. Normal ATA writes remain restricted to NullFS.
  Keep only one NullOS disk attached. A clone shares its template identifier.
- A corrupted image can fall back to the other valid slot. A signed kernel
  that hangs after launch requires manual slot selection. Both images share
  NullFS: booting an older kernel does not undo any user or package changes.
  Disk I/O failure, broken loader, or two invalid slots may require the original
  VDI or recovery ISO. Optical boots do not perform A/B writes.
- Packages commit before the separate kernel step. A failed kernel stage does
  not undo successful package updates. The fallback slot is reused on a later
  upgrade; it is not a historical archive. Keep independent backups.
- No live kernel patching, automatic reboot, native upstream Git or Wi-Fi
  driver change. The host helper still performs the Git fetch.

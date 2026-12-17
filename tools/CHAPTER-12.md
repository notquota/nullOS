# NullOS 12: direct signed updates (experimental)

Target: Chapter 11 A/B VDI, BIOS, IDE, current NullFS and the same RSA release
key. This source installer never accesses VirtualBox. Back up the powered-off
VM, including any snapshots, before testing a release. Prefer a clone.

## Build in the repository root on Linux / Codespaces

    python3 tools/nullos-12.py --check
    python3 tools/nullos-12.py --build 13

Use a fresh serial above every previously signed or installed serial. The first
command tests a temporary source tree. The second tests, installs and builds.
Without --build the installer stops after the source changes. The printed
--undo command only restores unchanged source files, not your VDI. --test tests
an already installed tree. --list and --show PATH inspect embedded sources.
The installer never pushes, starts a server or changes a signing key. The
build uses ~/.config/nullos/release713.pem and existing QCA9377 firmware.
Keep the key private. Extra packages: bash tools/build-12.sh 14 extra.npkg.
A failed release build leaves the source installation and any partial build
folder intact; inspect the log and use a new serial for the next attempt.

## Transition from B:12

1. Keep the existing VDI. Replace only NullPackages.bundle in the helper
   directory with the complete build-12-13/NullPackages.bundle while the
   helper is stopped. Start the same trusted helper in bundle mode. Example:
   py -3 .\NullRepo-12.py serve --git-bundle .\NullPackages.bundle
2. In the guest: ast net test, ast update --plan. Confirm release 13; then
   ast update and ast boot. Wait for verified A:13 before rebooting from the
   same VDI. B:12 should remain intact. Build 12 does not yet have the new
   reboot command. Keep the original recovery ISO, but do not mount a new ISO.
3. Direct HTTPS requires a published release. The default URL is the public
   nullos-releases branch of notquota/nullOS on raw.githubusercontent.com.
   Verify the license/redistribution rights of everything in the image
   (including embedded hardware firmware). Do not upload keys or the VDI.
   If authorized and ready to publish the artifacts publicly, run:
   python3 tools/branch10.py build-12-13/NullPackages.bundle --push
   This is a separate, deliberate Git push to the release branch, not main.
   A private repo that requires authentication will not work. No token belongs
   in the guest. Alternatively, after installing the sources and BEFORE
   building, edit tools/origin12.json to a list of one or two HTTPS directory
   URLs ending in /. Publish the contents of build-12-13/https/ with index.bin
   last. No redirects, compression, HTML wrappers or authentication. The
   second source is tried on DNS/TCP failure for the index only. No retry
   across origins after TLS, HTTP or signature errors. Allow time for caches.
4. Stop the helper. If a Windows named-pipe serial connection prevents startup,
   power off the VM and disable only that optional serial port, not the NAT NIC.
   Boot the VDI and run ast version, ast boot, ast net test, ast https,
   ast update --check, ast update --plan. Verify the hostname and serial.
   A successful no-change check is NOT a full upgrade test. Publish a newer
   test build with the helper stopped and use ast update. Verify B is staged,
   reboot and check ast version, ast boot and ast update --history.

## Behavior and recovery

- Root login does a read-only catalog comparison when DHCP is ready, otherwise
  defers. It does not install Git or any package. It can wait for the network.
  --check checks index freshness, not every file. --plan resolves packages.
  --index deliberately writes the signed index. Use ast update for a full sync.
- HTTPS uses the existing E1000 and IPv4 stack. No native Wi-Fi association,
  full Git client or general web browser. Optional host Git/gnano and Wi-Fi
  bridge features still require their own helpers. No automatic relay fallback.
  ast update --helper requests the original relay for one manual update.
- ast net reconnect resets DHCP. ast net speed reports the last HTTPS request
  average including handshake, not a link benchmark. ISO download shows ETA.
  Disk verification shows progress in 32-sector groups. The old BIOS boot
  loader itself has not changed. Do not reset while writing or verifying.
- A/B updates preserve the running slot. Packages commit separately BEFORE
  kernel staging. If interrupted, check ast boot and retry ast boot stage with
  the same release online. ast update --rollback verifies the older slot and
  tells you which key to press during the two-second boot prompt. This is
  manual one-boot recovery, not an automatic or permanent package rollback.
  Both kernels share NullFS. Keep independent backups. History is bounded and
  diagnostic, not a journal. reboot uses the keyboard controller; shutdown
  targets VirtualBox PIIX4 ACPI only. Both require root and flush the disk.
- TLS 1.2 ECDHE + AEAD via the vendored BearSSL source snapshot. Its source
  and MIT notice are included. To inspect, run python3 tools/tls12.py build-tls.
  X.509 checks hostname, chain and time. Configure RTC to UTC. RDRAND required.
  Build-time trust comes from /etc/ssl/certs/ca-certificates.crt or an explicitly
  trusted PEM CA bundle named by NULLOS_CA_FILE. Refresh roots by rebuilding.
  No online revocation checks. Catalog signatures and hashes remain mandatory.
- Tests: temporary RSA keys, loopback TLS and actual signed NPKG installation
  with relay calls forbidden, simulated TCP packets and disk fault injection.
  No live GitHub fetch or VirtualBox hardware test is performed by the installer.

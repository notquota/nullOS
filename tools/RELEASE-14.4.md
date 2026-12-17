# NullOS 14.4

## Build and install

In the 14.3 checkout in Codespaces, keep the existing local signing key.
Choose an unused release serial greater than the one in updates/index.
For a 14.3 installation on serial 17, use the following commands.

    python3 nullos-14.4.py --check
    python3 nullos-14.4.py --build 18

The second command includes all tests. For future builds use bash
tools/build-144.sh NEW_SERIAL. The default build still needs ntfs-3g on
Linux to create the NTFS template. QCA9377 firmware is optional for
Ethernet builds. The builder generates build-144-18/NullOS-14.4.iso and
updates/index plus the matching Null-*.bundle files. Publish the whole
new feed together on main. No source commit or push is automated.

The new release builder produces data directly, with no NullRepo script,
Git bundle server or Windows staging directory. Historical build tools
and isolated regression tests remain in the tree. The tests can print
messages about simulated host staging in temporary files.

## VirtualBox

Use the existing A/B VDI. Back it up before testing. Use adapter 1 with
NAT, Intel PRO/1000 MT Desktop (82540EM), and Cable Connected. Disable
the old Wi-Fi COM1 named pipe in VM settings if it points to a helper.
No serial endpoint, port forwarding or Windows Python process is needed.
NullOS sees eth0 even if the host is using Wi-Fi. The guest cannot select
host SSIDs. Physical QCA9377 support remains diagnostic only.

After publishing, these commands run as administrator on 14.3.

    ast net status
    ast https
    ast update --plan
    ast update

If no address is assigned, try ast net reconnect. The guest checks
certificates and signatures, caches verified bundles in /kernel/updates,
stages the kernel in the inactive slot and requests reboot after successful
verification and flush. An ISO boot supports package updates only. If
staging fails, inspect ast boot status and retry ast boot stage. Manual
staging still requires manual reboot.

## After boot

    ast version
    ast boot status
    ast net check
    git status
    git fetch
    git log
    git ls-files
    git rev-parse HEAD
    gnano /root/example.txt

The direct HTTPS check also accepts the former ast net parallel alias.
There is no fallback to a host server. An invalid listing stops the update.
gnano and nano use the guest NullEdit editor. Ctrl+O saves and Ctrl+X exits.
No file contents are sent to the host editor.

The built-in Git commands show a signed snapshot of the release payload
files. The snapshot identifies a temporary Git commit made from those files
before adding gitrefs and the signed index. It is independent of the source
checkout and contains one release commit. git fetch refreshes only the
gitrefs package using direct HTTPS. The installed snapshot works offline.
git hash-object still runs the local gitmini executable. The viewer does
not implement arbitrary remote clones, pushes or working-tree operations.

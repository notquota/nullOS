#include "rootfs.h"
#include "directory.h"
#include "../drivers/legacy.h"

bool rootfs_init(void)
{
    nf_load();
    static const char *const directories[] = {
        "/bin",
        "/dev",
        "/etc",
        "/home",
        "/root",
        "/profiles",
        "/system",
        "/tmp",
        "/usr",
        "/usr/bin",
        "/var",
        "/var/lib",
        "/var/lib/packages",
        "/var/log",
        "/boot",
        "/lib",
        "/mnt",
        "/opt",
        "/proc",
        "/run",
        "/sbin",
        "/sys",
        "/usr/lib",
        "/usr/share",
        "/var/cache",
        "/var/tmp",
        "/kernel",
        "/kernel/updates",
        "/packages",
        "/apps"
    };

    struct rtc_time time;

    uint32_t seconds = 0;

    if (rtc_read(&time)) {
        seconds =
            time.hour * 3600u
            + time.minute * 60u
            + time.second;
    }

    struct nullfs_entry entry;

    for (unsigned i = 0;
         i < sizeof(directories) / sizeof(directories[0]);
         ++i) {

        if (!nullfs_lookup(directories[i], &entry)) {
            if (!nullfs_create_entry(
                directories[i],
                NULLFS_DIRECTORY,
                seconds
            )) {
                return false;
            }
        } else if (entry.type != NULLFS_DIRECTORY) {
            return false;
        }
    }

    /* Root-only profile registry. */
    unsigned profiles_mode = 0700;
    unsigned profiles_uid = 0;

    if (!nf_attr("/profiles",
                 &profiles_mode,
                 &profiles_uid,
                 true)) {
        return false;
    }

    /*
     * Initialize system identification.
     */
    const char *path = "/etc/os-release";

    if (!nullfs_lookup(path, &entry)) {
        if (!nullfs_create_entry(
                path,
                NULLFS_FILE,
                seconds
            )
            || !nullfs_lookup(path, &entry)) {

            return false;
        }
    }

    if (entry.type != NULLFS_FILE) {
        return false;
    }

    static const char release[] =
        "NAME=NullOS\n"
        "ID=nullos\n"
        "VERSION=0.0.1\n";

    if (!entry.size
        && !nullfs_write_file(
            path,
            release,
            sizeof(release) - 1
        )) {

        return false;
    }

    return true;
}
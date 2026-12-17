#include "../drivers/wifi/ath10k/ce.h"
extern const char *net_bar_test(bool,uint32_t *);
#include "../drivers/wifi/ath10k/firmware.h"
#include "../drivers/net.h"

static void net_hex(
    struct vga_console *c,
    unsigned value,
    unsigned digits
)
{
    while (digits) {

        vga_putc(
            c,
            "0123456789abcdef"[
                (value >> (4 * --digits)) & 15
            ]
        );
    }
}

struct net_list {
    struct vga_console *c;

    bool wifi;

    unsigned count;
};

static void net_show(Pci device, void *ctx)
{
    struct net_list *list = ctx;

    struct vga_console *c = list->c;

    const char *name = wifi_name(device);

    if (list->wifi &&
        !name &&
        device.kind != 0x0280)
        return;

    ++list->count;

    net_hex(c, device.key >> 16, 2);

    vga_putc(c, ':');

    net_hex(c, (device.key >> 11) & 31, 2);

    vga_putc(c, '.');

    net_hex(c, (device.key >> 8) & 7, 1);

    vga_write(c, "  ");

    net_hex(c, device.id, 4);

    vga_putc(c, ':');

    net_hex(c, device.id >> 16, 4);

    vga_write(c, "  ");

    net_hex(c, device.kind, 4);

    vga_write(c, "  ");

    if (name)
        print_line(c, name);

    else if (device.id == 0x100E8086)
        print_line(c, "Intel 82540EM");

    else if (device.kind == 0x0280)
        print_line(c, "Other network controller (unconfirmed)");

    else if (device.kind == 0x0200)
        print_line(c, "Ethernet");

    else
        print_line(c, "");
}



#include "../drivers/ipv4.h"

static void ip_print(
    struct vga_console *c,
    IP address
)
{
    for (int k = 24; k >= 0; k -= 8) {

        if (k != 24)
            vga_putc(c, '.');

        number(c, (address >> k) & 255);
    }
}

static bool ip_parse(
    const char *p,
    IP *address
)
{
    *address = 0;

    for (int i = 0; i < 4; i++) {

        unsigned value = 0;
        unsigned digits = 0;

        while (*p >= '0' && *p <= '9') {

            if (++digits > 3)
                return false;

            value = 10 * value + (*p++ - '0');
        }

        if (!digits ||
            value > 255 ||
            (i < 3 && *p++ != '.'))
            return false;

        *address = (*address << 8) | value;
    }

    return !*p;
}

static void mac_print(
    struct vga_console *c,
    const uint8_t *address
)
{
    for (int i = 0; i < 6; i++) {

        if (i)
            vga_putc(c, ':');

        net_hex(c, address[i], 2);
    }
}


/* NETWORK STATUS */

static void net_status(struct vga_console *c)
{
    vga_write(c, "eth0  ");

    if (net4.up) {

        mac_print(c, eth_mac());

        vga_write(
            c,
            eth_link()
                ? "  link up  "
                : "  link down  "
        );
    }

    print_line(c, net4.state);

    Lease l = net4.lease;

    if (!l.ip)
        return;

    vga_write(c, "inet    ");

    ip_print(c, l.ip);

    vga_write(c, "  mask ");

    ip_print(c, l.mask);

    vga_write(c, "\ngateway ");

    ip_print(c, l.gw);

    vga_write(c, "  DNS ");

    ip_print(c, l.dns);

    vga_putc(c, '\n');

    uint64_t now = timer_ticks();

    uint64_t expires = net4.expires;

    if (expires == UINT64_MAX) {

        print_line(c, "Lease: unlimited");

    } else {

        metric(
            c,
            "Lease left (s): ",
            expires > now
                ? (expires - now) / 100
                : 0
        );
    }
}


/* STANDARD NETWORK COMMANDS */

#include "net77.inc"

static bool ip_cmd(
    struct vga_console *c,
    char *cmd,
    char *arg
)
{
    if (equal(cmd,"nslookup") || equal(cmd,"http")) {
        inet_cmd77(c,equal(cmd,"http"),arg);
        return true;
    }

    bool ip = equal(cmd, "ip");

    bool arp = equal(cmd, "arp");

    bool ping = equal(cmd, "ping");

    if (!ip &&
        !arp &&
        !ping &&
        !equal(cmd, "ifconfig"))
        return false;

    net_poll();

    Lease l = net4.lease;

    if (ping) {

        IP destination;

        uint64_t ticks = 0;

        if (!ip_parse(arg,&destination)) {
            const char *why=inet_resolve(arg,&destination);
            if(why){print_line(c,why);return true;}
        }

        const char *err = net_ping(
            destination,
            &ticks
        );

        if (err) {

            print_line(c, err);

        } else {

            vga_write(c, "Reply from ");

            ip_print(c, destination);

            vga_write(c, "  RTT: ");

            if (ticks)
                number(c, ticks * 10);
            else
                vga_write(c, "<10");

            print_line(c, " ms");
        }

    } else if (arp && equal(arg, "-a")) {

        unsigned count = 0;

        for (int i = 0; i < 8; i++) {

            Neighbor *entry = &net4.arp[i];

            if (entry->until <= timer_ticks())
                continue;

            ip_print(c, entry->ip);

            vga_write(c, "  ");

            mac_print(c, entry->mac);

            print_line(c, "  eth0");

            count++;
        }

        if (!count)
            print_line(c, "ARP cache empty.");

    } else if (ip && equal(arg, "route")) {

        if (!l.ip) {

            print_line(c, "No IPv4 routes.");

        } else {

            unsigned prefix = 0;

            for (IP m = l.mask; m; m <<= 1)
                prefix++;

            ip_print(c, l.ip & l.mask);

            vga_putc(c, '/');

            number(c, prefix);

            print_line(c, " dev eth0");

            if (l.gw) {

                vga_write(c, "default via ");

                ip_print(c, l.gw);

                print_line(c, " dev eth0");
            }
        }

    } else if (
        (ip && equal(arg, "addr")) ||
        (equal(cmd, "ifconfig") && !*arg)
    ) {

        net_status(c);

    } else {

        print_line(
            c,
            "ip addr | ip route | ifconfig | arp -a | ping IPv4"
        );
    }

    return true;
}


/* AST NETWORK MANAGER */

static void net_manage(
    struct vga_console *c,
    unsigned uid,
    char *rest
)
{
    net_poll();

    if (equal(rest, "stats")) {

        metric(c, "TX frames: ", net4.tx);

        metric(c, "TX bytes:  ", net4.txbytes);

        metric(c, "RX frames: ", net4.rx);

        metric(c, "RX bytes:  ", net4.rxbytes);

        metric(c, "TX failed: ", net4.failed);

        metric(c, "DHCP ACKs: ", net4.acks);

        return;
    }

    if (!*rest || equal(rest, "status")) {

        net_status(c);

        return;
    }

    if (uid) {

        print_line(c, "Root required.");

        return;
    }

    if (equal(rest, "down")) {

        net_stop();

    } else if (equal(rest, "renew")) {

        net_renew();

    } else if (
        equal(rest, "up") ||
        equal(rest, "test") || equal(rest, "reconnect")
    ) {
        if(equal(rest,"reconnect"))net_stop();
        net_start();

    } else {

        ast_reference(c, "net");

        return;
    }

    net_poll();

    if (equal(rest, "test") || equal(rest,"reconnect")) {

        uint64_t start = timer_ticks();

        while (net4.up &&
               !net4.lease.ip &&
               timer_ticks() - start < 600) {

            __asm__ volatile(
                "hlt" ::: "memory"
            );

            net_poll();
        }
    }

    net_status(c);
}



struct qca_scan {
    struct vga_console *c;

    unsigned count;
};

static void qca_visit(
    Pci device,
    void *ctx
)
{
    struct qca_scan *scan = ctx;

    struct vga_console *c = scan->c;

    QcaInfo info;

    if (!qca9377_read(device, &info))
        return;

    scan->count++;

    print_line(
        c,
        "Qualcomm Atheros QCA9377  168c:0042"
    );

    vga_write(c, "Subsystem: ");

    net_hex(c, info.subsystem, 4);

    vga_putc(c, ':');

    net_hex(
        c,
        info.subsystem >> 16,
        4
    );

    vga_write(c, "  Revision: ");

    net_hex(c, info.revision, 2);

    vga_putc(c, '\n');

    if (info.subsystem == 0x08A611ADu &&
        info.revision == 0x31) {

        print_line(
            c,
            "Matches the laptop's reported adapter."
        );
    }

    print_line(
        c,
        info.bar0
            ? "BAR0: memory assigned"
            : "BAR0: unavailable"
    );

    print_line(
        c,
        "PCI detected. Radio not initialized."
    );
}

#include "wifi.inc"
extern unsigned bmi_check(void);
static void net_cmd(
    struct vga_console *c,
    unsigned uid,
    char *arg,
    char *rest
)
{
    if (equal(arg,"net") && equal(rest,"internet")) {
        inet_cmd77(c,true,"example.com");
        return;
    }

    if(equal(arg,"wifi") && (equal(rest,"test") ||
       (rest[0]=='h' && rest[1]=='o' && rest[2]=='s' && rest[3]=='t' &&
        (!rest[4] || rest[4]==' ')))) {
        if(uid){print_line(c,"Root required.");return;}
        if(rest[0]=='h'){wifi_host(c,split(rest));return;}
        net_cmd(c,uid,"wifi","status");
        net_cmd(c,uid,"wifi","firmware");
        CeStats st;
        const char *err=ce_test(&st);
        if(err){print_line(c,err);return;}
        metric(c,"CE bytes: ",st.bytes);
        unsigned n=bmi_check();
        if(n) metric(c,"BMI frames (CPU loopback): ",n);
        else print_line(c,"BMI loopback failed.");
        net_cmd(c,uid,"net","mmio");
        net_poll();net_status(c);
        return;
    }


    if (equal(arg, "wifi") &&
        equal(rest, "dma")) {

        if (uid) {

            print_line(
                c,
                "Root required."
            );

            return;
        }

        CeStats stats;

        const char *error =
            ce_test(&stats);

        if (error) {

            print_line(c, error);

            return;
        }

        print_line(
            c,
            "CE0 software ring: PASS"
        );

        metric(
            c,
            "Verified bytes: ",
            stats.bytes
        );

        metric(
            c,
            "Descriptors:    ",
            stats.descriptors
        );

        metric(
            c,
            "Ring wraps:     ",
            stats.wraps
        );

        print_line(
            c,
            "CPU test only. No device DMA."
        );

        return;
    }


    if ((equal(arg, "wifi") ||
         equal(arg, "net")) &&
        equal(rest, "mmio")) {

        if (uid) {

            print_line(
                c,
                "Root required."
            );

            return;
        }

        bool wifi = equal(arg, "wifi");

        uint32_t status = 0;

        const char *error =
            net_bar_test(
                wifi,
                &status
            );

        if (error) {

            print_line(c, error);

        } else if (wifi) {

            print_line(
                c,
                "QCA9377 BAR0 mapped and released."
            );

            print_line(
                c,
                "No wireless register read."
            );

        } else if (
            status == 0xFFFFFFFFu
        ) {

            print_line(
                c,
                "E1000 read returned all ones."
            );

        } else {

            vga_write(
                c,
                "E1000 STATUS = 0x"
            );

            net_hex(c, status, 8);

            print_line(
                c,
                (status & 2)
                    ? "  link up"
                    : "  link down"
            );
        }

        return;
    }


    /*
     * AST WIFI FIRMWARE
     */

    if (equal(arg, "wifi") &&
        equal(rest, "firmware")) {

        AthBundle bundle;

        const char *error =
            ath9377_load(&bundle);

        if (error) {

            print_line(c, error);

            return;
        }

        print_line(
            c,
            "QCA9377 / firmware-6.bin"
        );

        vga_write(c, "Version: ");

        print_line(
            c,
            bundle.version[0]
                ? bundle.version
                : "not supplied"
        );

        metric(
            c,
            "Image bytes: ",
            bundle.image.n
        );

        metric(
            c,
            "OTP bytes: ",
            bundle.otp.n
        );

        metric(
            c,
            "Board data records: ",
            bundle.records
        );

        if (bundle.board.p) {
            print_line(c,"11ad:08a6 PCI candidate found.");
            metric(c,"Board bytes: ",bundle.board.n);
        } else {
            print_line(c,"No exact PCI match.");
        }

        print_line(
            c,
            "Parsed in RAM. Radio not started."
        );

        return;
    }

    if (equal(arg, "wifi") &&
        equal(rest, "selftest")) {

        Pci test = {
            .id = 0x0042168cu,
            .kind = 0x0280
        };

        const char *name = wifi_name(test);

        print_line(
            c,
            name ? name : "No match."
        );

        print_line(
            c,
            name
                ? "PASS: simulated PCI ID only."
                : "FAIL: PCI ID lookup."
        );

        return;
    }

    if (equal(arg, "wifi") &&
        equal(rest, "status")) {

        struct qca_scan scan = {
            c,
            0
        };

        pci_walk(qca_visit, &scan);

        if (!scan.count)
            print_line(
                c,
                "QCA9377 not visible on this PCI bus."
            );

        return;
    }

    /*
     * PCI and wireless identification.
     */

    if (!equal(arg, "net")) {

        if (*rest) {
            ast_reference(c, arg);
            return;
        }

        struct net_list list = {
            c,
            equal(arg, "wifi"),
            0
        };

        print_line(
            c,
            "BUS      VEN:DEV    CLASS"
        );

        pci_walk(net_show, &list);

        if (!list.count)
            print_line(c, "No matching PCI devices.");

        if (list.wifi)
            print_line(
                c,
                "PCI detection only. No radio driver active."
            );

        return;
    }

    /*
     * Network initialization.
     */

    net_manage(c, uid, rest);
}

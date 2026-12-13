#include "ipv4.h"

#define DATA __attribute__((section(".data")))
#define ALL UINT32_MAX

enum {
    OFF,
    SELECTING,
    REQUESTING,
    BOUND,
    RENEWING,
    REBINDING
};

Network net4 DATA = {
    .state = "down"
};

static struct {
    uint8_t in[1514];
    uint8_t out[1514];

    int phase;

    uint32_t xid;
    uint32_t seq;

    uint64_t retry;
    uint64_t renew;
    uint64_t rebind;
    uint64_t sent;
    uint64_t arp_due;

    IP wanted;
    IP server;
    IP peer;

    unsigned next;
    unsigned tries;

    bool pong;
} s DATA = {0};


/* ======================================================
 * BYTE ORDER
 * ====================================================== */

static unsigned g16(const uint8_t *p)
{
    return p[0] * 256u + p[1];
}

static IP g32(const uint8_t *p)
{
    return ((IP)g16(p) << 16) |
           g16(p + 2);
}

static void w16(uint8_t *p, unsigned x)
{
    p[0] = x >> 8;
    p[1] = x;
}

static void w32(uint8_t *p, IP x)
{
    w16(p, x >> 16);
    w16(p + 2, x);
}


/* ======================================================
 * MAC UTILITIES
 * ====================================================== */

static void copy6(
    uint8_t *destination,
    const uint8_t *source
)
{
    for (int i = 0; i < 6; i++)
        destination[i] = source[i];
}

static bool same6(
    const uint8_t *a,
    const uint8_t *b
)
{
    for (int i = 0; i < 6; i++) {

        if (a[i] != b[i])
            return false;
    }

    return true;
}


/* ======================================================
 * INTERNET CHECKSUM
 * ====================================================== */

static uint16_t check(
    const uint8_t *p,
    unsigned n,
    uint32_t sum
)
{
    while (n >= 2) {

        sum += g16(p);

        p += 2;
        n -= 2;
    }

    if (n)
        sum += p[0] * 256u;

    while (sum >> 16)
        sum = (sum & 65535) + (sum >> 16);

    return (uint16_t)~sum;
}

static bool unicast(IP address)
{
    return (address >> 24) &&
           (address >> 24) < 224 &&
           (address >> 24) != 127;
}


/* ======================================================
 * ETHERNET FRAME BUILDER
 * ====================================================== */

static void frame(
    const uint8_t *mac,
    unsigned type,
    unsigned size
)
{
    for (unsigned i = 0; i < size; i++)
        s.out[i] = 0;

    for (int i = 0; i < 6; i++)
        s.out[i] = mac ? mac[i] : 255;

    copy6(s.out + 6, eth_mac());

    w16(s.out + 12, type);
}

static bool send_frame(unsigned n)
{
    if (!eth_send(s.out, n)) {

        net4.failed++;

        return false;
    }

    net4.tx++;
    net4.txbytes += n;

    return true;
}


/* ======================================================
 * IPV4 PACKET BUILDER
 * ====================================================== */

static uint8_t *ipv4(
    const uint8_t *mac,
    IP source,
    IP destination,
    unsigned protocol,
    unsigned length
)
{
    frame(mac, 0x0800, 34 + length);

    uint8_t *h = s.out + 14;

    h[0] = 0x45;

    w16(h + 2, 20 + length);

    h[8] = 64;
    h[9] = protocol;

    w32(h + 12, source);
    w32(h + 16, destination);

    w16(h + 10, check(h, 20, 0));

    return h + 20;
}

#define L (net4.lease)


/* ======================================================
 * ADDRESS RESOLUTION PROTOCOL
 * ====================================================== */

static void arp_send(
    IP target,
    const uint8_t *mac
)
{
    frame(mac, 0x0806, 60);

    uint8_t *a = s.out + 14;

    w16(a, 1);
    w16(a + 2, 0x0800);

    a[4] = 6;
    a[5] = 4;

    w16(a + 6, mac ? 2 : 1);

    copy6(a + 8, eth_mac());

    w32(a + 14, L.ip);

    if (mac)
        copy6(a + 18, mac);

    w32(a + 24, target);

    send_frame(60);
}

static void arp_in(const uint8_t *a)
{
    IP source = g32(a + 14);

    unsigned op = g16(a + 6);

    if (!L.ip ||
        g32(a) != 0x00010800 ||
        g16(a + 4) != 0x0604 ||
        (op != 1 && op != 2) ||
        !same6(a + 8, s.in + 6) ||
        (a[8] & 1) ||
        g32(a + 24) != L.ip ||
        source == L.ip ||
        (op == 2 && !same6(a + 18, eth_mac())))
        return;

    if (unicast(source) &&
        ((source ^ L.ip) & L.mask) == 0) {

        unsigned i = 0;

        while (i < 8 &&
               net4.arp[i].ip != source)
            i++;

        if (i == 8)
            i = s.next++ % 8;

        Neighbor *entry = &net4.arp[i];

        entry->ip = source;

        /* 60-second cache lifetime. */

        entry->until = timer_ticks() + 6000;

        copy6(entry->mac, a + 8);
    }

    if (op == 1)
        arp_send(source, a + 8);
}


/* ======================================================
 * ROUTING
 * ====================================================== */

static IP hop(IP destination)
{
    if ((destination ^ L.ip) & L.mask)
        return L.gw;

    return destination;
}

static const uint8_t *lookup(IP destination)
{
    IP via = hop(destination);

    for (int i = 0; i < 8; i++) {

        Neighbor *entry = &net4.arp[i];

        if (entry->ip == via &&
            entry->until > timer_ticks())
            return entry->mac;
    }

    return 0;
}


/* ======================================================
 * DHCP STATE MANAGEMENT
 * ====================================================== */

static void phase(int p)
{
    static const char *const names[] = {
        "down",
        "discovering",
        "requesting",
        "bound",
        "renewing",
        "rebinding"
    };

    net4.state = names[p];

    s.phase = p;

    s.retry = 0;
    s.arp_due = 0;
    s.tries = 0;
}

static void forget(void)
{
    L = (Lease){0};

    net4.expires = 0;

    for (int i = 0; i < 8; i++)
        net4.arp[i].until = 0;

    s.peer = 0;
}

static void transaction(void)
{
    s.xid =
        (uint32_t)timer_ticks() ^
        g32(eth_mac() + 2) ^
        (++s.seq * 2654435761u);
}

static void discover(void)
{
    forget();

    transaction();

    phase(SELECTING);
}


/* ======================================================
 * NETWORK DEVICE MANAGEMENT
 * ====================================================== */

void net_start(void)
{
    if (net4.up)
        return;

    const char *err = eth_up();

    if (err) {

        net4.state = err;

        return;
    }

    net4.up = true;

    discover();
}

void net_stop(void)
{
    forget();

    phase(OFF);

    net4.up = false;

    eth_stop();
}

void net_renew(void)
{
    if (!net4.up) {

        net_start();

    } else if (!L.ip) {

        discover();

    } else {

        transaction();

        phase(RENEWING);
    }
}


/* ======================================================
 * DHCP DISCOVER / REQUEST / RENEW
 * ====================================================== */

static void request(uint64_t now)
{
    bool renew = s.phase == RENEWING;

    IP destination = renew ? L.server : ALL;

    const uint8_t *mac =
        renew ? lookup(destination) : 0;

    if (renew && !mac) {

        if (now >= s.arp_due &&
            hop(destination)) {

            arp_send(hop(destination), 0);

            s.arp_due = now + 100;
        }

        return;
    }

    uint8_t *udp = ipv4(
        mac,
        L.ip,
        destination,
        17,
        308
    );

    uint8_t *b = udp + 8;

    /* UDP client and server ports. */

    w16(udp, 68);
    w16(udp + 2, 67);
    w16(udp + 4, 308);

    /* BOOTP header. */

    b[0] = 1;
    b[1] = 1;
    b[2] = 6;

    w32(b + 4, s.xid);

    if (!L.ip)
        b[10] = 128;

    w32(b + 12, L.ip);

    copy6(b + 28, eth_mac());

    /* DHCP magic cookie. */

    w32(b + 236, 0x63825363);

    uint8_t *o = b + 240;

    /* Message type. */

    *o++ = 53;
    *o++ = 1;

    *o++ = s.phase == SELECTING ? 1 : 3;

    if (s.phase == REQUESTING) {

        /* Requested IPv4 address. */

        *o++ = 50;
        *o++ = 4;

        w32(o, s.wanted);

        o += 4;

        /* Selected DHCP server. */

        *o++ = 54;
        *o++ = 4;

        w32(o, s.server);

        o += 4;
    }

    /* Request mask, gateway, DNS and lease timers. */

    const uint8_t list[] = {
        55, 6,
        1, 3, 6, 51, 58, 59,
        255
    };

    for (unsigned i = 0; i < sizeof list; i++)
        *o++ = list[i];

    s.sent = now;

    /* Retry delay with exponential backoff. */

    s.retry =
        now + (400u << (s.tries < 4 ? s.tries : 4));

    s.tries++;

    send_frame(342);
}


/* ======================================================
 * DHCP RESPONSE PROCESSING
 * ====================================================== */

static void dhcp_in(
    const uint8_t *udp,
    unsigned n
)
{
    if (n < 248 ||
        g16(udp) != 67 ||
        g16(udp + 2) != 68 ||
        g16(udp + 4) != n ||
        s.phase == BOUND)
        return;

    const uint8_t *b = udp + 8;

    if (b[0] != 2 ||
        b[1] != 1 ||
        b[2] != 6 ||
        g32(b + 4) != s.xid ||
        !same6(b + 28, eth_mac()) ||
        g32(b + 236) != 0x63825363)
        return;

    Lease a = {
        .ip = g32(b + 16)
    };

    unsigned type = 0;

    const uint8_t *p = b + 240;

    const uint8_t *end = udp + n;

    while (p < end) {

        unsigned code = *p++;

        if (!code)
            continue;

        if (code == 255)
            break;

        if (p == end)
            return;

        unsigned length = *p++;

        if ((unsigned)(end - p) < length)
            return;

        if (code == 53 && length == 1)
            type = *p;

        if (length >= 4) {

            IP value = g32(p);

            switch (code) {

            case 1:
                a.mask = value;
                break;

            case 3:
                a.gw = value;
                break;

            case 6:
                a.dns = value;
                break;

            case 51:
                a.life = value;
                break;

            case 54:
                a.server = value;
                break;

            case 58:
                a.t1 = value;
                break;

            case 59:
                a.t2 = value;
                break;
            }
        }

        p += length;
    }

    if (!unicast(a.server))
        return;

    /*
     * DHCP OFFER
     */

    if (s.phase == SELECTING) {

        if (type == 2 && unicast(a.ip)) {

            s.wanted = a.ip;
            s.server = a.server;

            phase(REQUESTING);
        }

        return;
    }

    if ((s.phase == REQUESTING &&
         a.server != s.server) ||
        (s.phase == RENEWING &&
         a.server != L.server))
        return;

    /*
     * DHCP NAK
     */

    if (type == 6) {

        discover();

        s.retry = timer_ticks() + 100;

        return;
    }

    /*
     * DHCP ACK
     */

    if (type != 5 || !a.life)
        return;

    if (!a.ip)
        a.ip = L.ip;

    if (!unicast(a.ip) ||
        a.ip != (L.ip ? L.ip : s.wanted))
        return;

    if (!a.mask)
        a.mask = L.mask;

    if (!a.gw)
        a.gw = L.gw;

    if (!a.dns)
        a.dns = L.dns;

    /*
     * Verify that the subnet mask is contiguous.
     */

    if (!a.mask ||
        (~a.mask & (~a.mask + 1u)))
        return;

    if (a.gw &&
        (!unicast(a.gw) ||
        ((a.gw ^ a.ip) & a.mask)))
        a.gw = 0;

    uint64_t duration =
        (uint64_t)a.life * 100;

    uint64_t t1 =
        a.t1 ? 100ull * a.t1 : duration / 2;

    uint64_t t2 =
        a.t2 ? 100ull * a.t2 : duration * 7 / 8;

    if (t1 >= t2 || t2 >= duration) {

        t1 = duration / 2;

        t2 = duration * 7 / 8;
    }

    L = a;

    net4.acks++;

    phase(BOUND);

    s.renew = s.sent + t1;

    s.rebind = s.sent + t2;

    net4.expires = s.sent + duration;

    if (a.life == ALL) {

        s.renew = UINT64_MAX;

        s.rebind = UINT64_MAX;

        net4.expires = UINT64_MAX;
    }
}


/* ======================================================
 * PACKET RECEIVER
 * ====================================================== */

static void input77(IP,IP,unsigned,const uint8_t *,unsigned);

static void receive(unsigned n)
{
    const uint8_t *f = s.in;

    const uint8_t *h = f + 14;

    if (n < 14)
        return;

    /*
     * ARP
     */

    if (g16(f + 12) == 0x0806) {

        if (n >= 42)
            arp_in(h);

        return;
    }

    /*
     * IPv4
     */

    if (g16(f + 12) != 0x0800 ||
        n < 34 ||
        (h[0] >> 4) != 4)
        return;

    unsigned hl = (h[0] & 15) * 4;

    unsigned length = g16(h + 2);

    if (hl < 20 ||
        length < hl + 8 ||
        length > n - 14 ||
        !h[8] ||
        (g16(h + 6) & 0x3FFF) ||
        check(h, hl, 0))
        return;

    const uint8_t *p = h + hl;

    length -= hl;

    IP source = g32(h + 12);

    IP destination = g32(h + 16);
    /* Keep DHCP port 68 on the original path. */
    if (h[9]==6 || (h[9]==17 && g16(p+2)!=68)) {
        input77(source,destination,h[9],p,length);
        return;
    }


    /*
     * UDP / DHCP
     */

    if (h[9] == 17) {

        unsigned sum = 17 + length;

        for (int j = 12; j < 20; j += 2)
            sum += g16(h + j);

        if (!g16(p + 6) ||
            !check(p, length, sum))
            dhcp_in(p, length);

        return;
    }

    /*
     * ICMP
     */

    if (h[9] != 1 ||
        !L.ip ||
        destination != L.ip ||
        !unicast(source) ||
        p[1] ||
        check(p, length, 0))
        return;

    /*
     * Echo reply.
     */

    if (p[0] == 0 &&
        source == s.peer &&
        length == 12 &&
        g32(p + 4) == s.seq &&
        g32(p + 8) == 0x4E554C4C)
        s.pong = true;

    /*
     * Respond to incoming unicast echo requests.
     */

    if (p[0] == 8 &&
        length <= 1480 &&
        same6(f, eth_mac())) {

        uint8_t *reply = ipv4(
            f + 6,
            L.ip,
            source,
            1,
            length
        );

        for (unsigned i = 4; i < length; i++)
            reply[i] = p[i];

        w16(
            reply + 2,
            check(reply, length, 0)
        );

        send_frame(34 + length);
    }
}


/* ======================================================
 * NETWORK PROCESSING LOOP
 * ====================================================== */

void net_poll(void)
{
    if (!net4.up)
        return;

    uint64_t now = timer_ticks();

    if (L.ip && now >= net4.expires)
        discover();

    if (!eth_link())
        return;

    /*
     * Handle lease renewal and rebinding.
     */

    if (L.ip &&
        now >= s.rebind &&
        s.phase != REBINDING) {

        if (s.phase == BOUND)
            transaction();

        phase(REBINDING);

    } else if (
        s.phase == BOUND &&
        now >= s.renew
    ) {

        net_renew();
    }

    /*
     * Process a bounded number of packets per poll.
     */

    for (int i = 0; i < 8; i++) {

        unsigned n = eth_recv(
            s.in,
            sizeof s.in
        );

        if (!n)
            break;

        net4.rx++;

        net4.rxbytes += n;

        receive(n);
    }

    /*
     * DHCP retry handling.
     */

    if (s.phase != BOUND &&
        now >= s.retry) {

        if (s.phase == REQUESTING &&
            s.tries >= 3)
            discover();

        request(now);
    }
}


/* ======================================================
 * ICMP PING
 * ====================================================== */

const char *net_ping(
    IP destination,
    uint64_t *ticks
)
{
    net_poll();

    if (!eth_link() || !L.ip)
        return "No active IPv4 lease or link.";

    if (!unicast(destination) ||
        destination == L.ip ||
        destination == (L.ip | ~L.mask))
        return "Use another host's unicast address.";

    IP via = hop(destination);

    if (!via)
        return "No route.";

    const uint8_t *mac = lookup(destination);

    /*
     * Resolve next-hop MAC address.
     */

    for (int i = 0; i < 3 && !mac; i++) {

        arp_send(via, 0);

        uint64_t start = timer_ticks();

        while (!mac &&
               timer_ticks() - start < 100) {

            net_poll();

            mac = lookup(destination);

            if (!mac)
                __asm__ volatile(
                    "hlt" ::: "memory"
                );
        }
    }

    if (!mac || !L.ip)
        return "ARP timeout.";

    /*
     * Build ICMP echo request.
     */

    uint8_t *p = ipv4(
        mac,
        L.ip,
        destination,
        1,
        12
    );

    p[0] = 8;

    w32(p + 4, ++s.seq);

    w32(p + 8, 0x4E554C4C);

    w16(p + 2, check(p, 12, 0));

    s.pong = false;

    s.peer = destination;

    uint64_t start = timer_ticks();

    if (!send_frame(46)) {

        s.peer = 0;

        return "TX failed.";
    }

    while (!s.pong &&
           timer_ticks() - start < 200) {

        net_poll();

        if (!s.pong)
            __asm__ volatile(
                "hlt" ::: "memory"
            );
    }

    *ticks = timer_ticks() - start;

    s.peer = 0;

    return s.pong ? 0 : "Echo timeout.";
}

#include "inet77.inc"

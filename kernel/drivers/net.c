#include "net.h"
#include "legacy.h"
#include "../arch/x86_64/io.h"

/* ======================================================
 * 32-BIT PORT I/O
 * ====================================================== */

static void put32(uint16_t port, uint32_t value)
{
    __asm__ volatile(
        "outl %0, %1"
        :
        : "a"(value), "Nd"(port)
        : "memory"
    );
}

static uint32_t get32(uint16_t port)
{
    uint32_t value;

    __asm__ volatile(
        "inl %1, %0"
        : "=a"(value)
        : "Nd"(port)
        : "memory"
    );

    return value;
}

/* ======================================================
 * PCI CONFIGURATION
 *
 * Single-CPU, shell-context access only.
 * ====================================================== */

static uint32_t cfg(uint32_t key, unsigned offset)
{
    put32(0xCF8, key | offset);

    return get32(0xCFC);
}

static void command(uint32_t key, uint16_t bits)
{
    put32(0xCF8, key | 4);

    outw(0xCFC, bits);
}

/* ======================================================
 * PCI ENUMERATION
 * ====================================================== */

void pci_walk(PciVisit visit, void *ctx)
{
    for (unsigned slot = 0; slot < 256 * 32; slot++) {

        unsigned count = 1;

        for (unsigned f = 0; f < count; f++) {

            uint32_t key =
                0x80000000u |
                (slot << 11) |
                (f << 8);

            uint32_t id = cfg(key, 0);

            if ((uint16_t)id == 0xFFFF)
                continue;

            if (!f && (cfg(key, 12) & 0x800000))
                count = 8;

            Pci device = {
                .key = key,
                .id = id,
                .kind = cfg(key, 8) >> 16
            };

            visit(device, ctx);
        }
    }
}

/* ======================================================
 * WIRELESS DEVICE IDENTIFICATION
 * ====================================================== */

const char *wifi_name(Pci device)
{
    switch (device.id) {
    case 0x0042168cu:
        return "Qualcomm QCA9377 (ath10k)";


#if __has_include("ath_ids.inc")
#include "ath_ids.inc"
#endif

    default:
        return 0;
    }
}

/* ======================================================
 * INTEL E1000 DISCOVERY
 * ====================================================== */

static void find_card(Pci device, void *ctx)
{
    uint32_t *key = ctx;

    if (!*key &&
        device.id == 0x100E8086 &&
        device.kind == 0x0200) {

        *key = device.key;
    }
}

static uint16_t io_bar(uint32_t key)
{
    for (unsigned r = 16; r <= 36; r += 4) {

        uint32_t bar = cfg(key, r);

        if (bar & 1) {

            bar &= ~3u;

            if (bar >= 0x1000 && bar <= 0xFFF8)
                return bar;

        } else if ((bar & 6) == 4) {

            /* Skip upper half of a 64-bit BAR. */

            r += 4;
        }
    }

    return 0;
}

/* ======================================================
 * DMA DESCRIPTORS
 * ====================================================== */

enum {
    N = 8,
    BUF = 2048
};

typedef struct {
    uint64_t addr;

    uint16_t len;
    uint16_t sum;

    uint8_t status;
    uint8_t errors;

    uint16_t special;
} Rx;

typedef struct {
    uint64_t addr;

    uint16_t len;

    uint8_t cso;
    uint8_t cmd;
    uint8_t status;
    uint8_t css;

    uint16_t special;
} Tx;

_Static_assert(
    sizeof(Rx) == 16 && sizeof(Tx) == 16,
    "Invalid E1000 descriptor size"
);

/*
 * NullOS currently requires initialized .data storage.
 *
 * These addresses rely on the kernel's identity-mapped
 * physical memory layout.
 */

static struct {
    volatile Rx rx[N];
    volatile Tx tx[N];

    uint8_t in[N][BUF];
    uint8_t out[BUF];

    uint8_t mac[6];

    uint16_t port;

    unsigned ri;
    unsigned ti;

    bool ready;
    bool drop;
    bool pending;

} nic __attribute__((
    section(".data"),
    aligned(128)
)) = {0};

/* ======================================================
 * E1000 REGISTER ACCESS
 * ====================================================== */

static void wr(unsigned reg, uint32_t value)
{
    put32(nic.port, reg);
    put32(nic.port + 4, value);
}

static uint32_t rd(unsigned reg)
{
    put32(nic.port, reg);

    return get32(nic.port + 4);
}

static void ring(
    unsigned base,
    uintptr_t address,
    unsigned tail
)
{
    wr(base, address);
    wr(base + 4, address >> 32);

    wr(base + 8, N * 16);

    wr(base + 16, 0);
    wr(base + 24, tail);
}

/* ======================================================
 * E1000 INITIALIZATION
 * ====================================================== */

const char *eth_up(void)
{
    if (nic.ready)
        return 0;

    uint32_t key = 0;

    pci_walk(find_card, &key);

    if (!key)
        return "No 8086:100e. Select PRO/1000 MT Desktop.";

    nic.port = io_bar(key);

    if (!nic.port)
        return "No usable Ethernet I/O BAR.";

    uint16_t old = cfg(key, 4);

    command(key, old | 1);

    const char *err = "E1000 reset failed.";

    if (!(cfg(key, 4) & 1) ||
        rd(8) == 0xFFFFFFFFu)
        goto fail;

    /* Disable interrupts. */

    wr(0x00D8, ~0u);

    /* Disable receive and transmit. */

    wr(0x0100, 0);
    wr(0x0400, 0);

    /* Reset controller. */

    wr(0, rd(0) | (1u << 26));

    uint64_t start = timer_ticks();

    while (timer_ticks() - start < 3)
        __asm__ volatile("pause");

    if (rd(0) & (1u << 26))
        goto fail;

    wr(0x00D8, ~0u);

    (void)rd(0x00C0);

    /* Read hardware MAC address. */

    uint32_t lo = rd(0x5400);
    uint32_t hi = rd(0x5404);

    err = "E1000 invalid MAC address.";

    if ((lo & 1) || !(lo | (hi & 65535)))
        goto fail;

    for (unsigned i = 0; i < 6; i++) {

        nic.mac[i] =
            (i < 4 ? lo : hi) >>
            (8 * (i % 4));
    }

    /* Enable receive address. */

    wr(
        0x5404,
        (hi & 65535) | 0x80000000u
    );

    /* Set link up. */

    wr(0, (rd(0) & ~8u) | 0x40);

    /* Prepare descriptor rings. */

    for (unsigned i = 0; i < N; i++) {

        nic.rx[i]=(Rx){0};
        nic.tx[i]=(Tx){0};
        nic.rx[i].addr =
            (uintptr_t)nic.in[i];

        nic.tx[i].addr =
            (uintptr_t)nic.out;
    }

    nic.ri=nic.ti=0;
    nic.drop=nic.pending=false;
    ring(
        0x2800,
        (uintptr_t)nic.rx,
        N - 1
    );

    ring(
        0x3800,
        (uintptr_t)nic.tx,
        0
    );

    /* Enable PCI I/O and bus mastering. */

    command(key, old | 5);

    err = "PCI bus mastering unavailable.";

    if ((cfg(key, 4) & 5) != 5)
        goto fail;

    /* Transmit inter-packet gap. */

    wr(
        0x0410,
        10 | (8 << 10) | (6 << 20)
    );

    /* Transmit configuration. */

    wr(
        0x0400,
        2 | 8 | (15 << 4) | (64 << 12)
    );

    /* Receive configuration. */

    wr(
        0x0100,
        2 | (1 << 15) | (1 << 26)
    );

    nic.ready = true;

    return 0;

fail:

    command(key, old);

    return err;
}

/* ======================================================
 * DEVICE STATUS
 * ====================================================== */

const uint8_t *eth_mac(void)
{
    return nic.ready ? nic.mac : 0;
}

bool eth_link(void)
{
    return nic.ready && (rd(8) & 2);
}

/* ======================================================
 * PACKET TRANSMISSION
 * ====================================================== */

bool eth_send(
    const uint8_t *data,
    unsigned size
)
{
    if (!data ||
        size < 14 ||
        size > 1514 ||
        !eth_link())
        return false;

    if (nic.pending &&
        !(nic.tx[(nic.ti + N - 1) % N].status & 1))
        return false;

    nic.pending = true;

    volatile Tx *t = &nic.tx[nic.ti];

    for (unsigned i = 0; i < size; i++)
        nic.out[i] = data[i];

    t->len = size;
    t->cmd = 0x0B;
    t->status = 0;

    __asm__ volatile("sfence" ::: "memory");

    nic.ti = (nic.ti + 1) % N;

    wr(0x3818, nic.ti);

    uint64_t start = timer_ticks();

    while (!(t->status & 1)) {

        if (timer_ticks() - start >= 100)
            return false;
    }

    nic.pending = false;

    return !(t->status & 14);
}

/* ======================================================
 * PACKET RECEPTION
 * ====================================================== */

unsigned eth_recv(
    uint8_t *out,
    unsigned capacity
)
{
    if (!nic.ready || !out)
        return 0;

    volatile Rx *r = &nic.rx[nic.ri];

    if (!(r->status & 1))
        return 0;

    __asm__ volatile("lfence" ::: "memory");

    unsigned size = r->len;

    bool last = (r->status & 2) != 0;

    if (!last ||
        nic.drop ||
        r->errors ||
        size < 14 ||
        size > 1514 ||
        size > capacity)
        size = 0;

    nic.drop = !last;

    for (unsigned i = 0; i < size; i++)
        out[i] = nic.in[nic.ri][i];

    r->status = 0;

    __asm__ volatile("mfence" ::: "memory");

    wr(0x2818, nic.ri);

    nic.ri = (nic.ri + 1) % N;

    return size;
}

/* Stop Ethernet controller. */

void eth_stop(void)
{
    if (!nic.ready)
        return;

    wr(0x00D8, ~0u);
    wr(0x0100, 0);
    wr(0x0400, 0);

    (void)rd(8);

    uint32_t key = 0;

    pci_walk(find_card, &key);

    if (key)
        command(key, cfg(key, 4) & ~4u);

    nic.ready = false;
}


/* ======================================================
 * QUALCOMM ATHEROS QCA9377
 * PCI vendor: 168C
 * PCI device: 0042
 *
 * Read-only hardware discovery.
 * ====================================================== */

bool qca9377_read(
    Pci device,
    QcaInfo *info
)
{
    if (!info ||
        device.id != 0x0042168cu ||
        cfg(device.key, 0) != device.id)
        return false;

    /*
     * Read PCI revision.
     */

    info->revision =
        (uint8_t)cfg(device.key, 8);

    /*
     * Read subsystem vendor and device.
     */

    info->subsystem =
        cfg(device.key, 0x2C);

    /*
     * Read physical BAR0 address.
     *
     * Do not dereference it until the MMIO
     * mapping implementation is installed.
     */

    info->bar0 = 0;

    uint32_t low =
        cfg(device.key, 0x10);

    if (!(low & 1) &&
        ((low & 6) == 0 ||
         (low & 6) == 4)) {

        info->bar0 = low & ~15u;

        if ((low & 6) == 4) {

            info->bar0 |=
                (uint64_t)cfg(
                    device.key,
                    0x14
                ) << 32;
        }
    }

    return true;
}


/* ======================================================
 * PCI MMIO DIAGNOSTICS
 * ====================================================== */

extern const char *bar_page_test(
    uint64_t physical,
    uint32_t *status
);

struct bar_find {
    uint32_t id;
    uint32_t key;
};

static void bar_visit(
    Pci device,
    void *argument
)
{
    struct bar_find *find = argument;

    if (device.id == find->id &&
        !find->key)
        find->key = device.key;
}


/* ======================================================
 * NETWORK ADAPTER MMIO TEST
 * ====================================================== */

const char *net_bar_test(
    bool wifi,
    uint32_t *status
)
{
    struct bar_find find = {
        wifi
            ? 0x0042168cu
            : 0x100E8086u,
        0
    };

    pci_walk(bar_visit, &find);

    if (!find.key)
        return wifi
            ? "QCA9377 not visible on PCI."
            : "No Intel 82540EM.";

    /*
     * Confirm the device still exists.
     */

    if (cfg(find.key, 0) != find.id)
        return "PCI ID changed.";

    /*
     * Read BAR0.
     */

    uint32_t low =
        cfg(find.key, 0x10);

    if ((low & 1) ||
        ((low & 6) != 0 &&
         (low & 6) != 4))
        return "Unsupported BAR0 type.";

    uint64_t base = low & ~15u;

    /*
     * Process 64-bit memory BARs.
     */

    if ((low & 6) == 4) {

        base |=
            (uint64_t)cfg(
                find.key,
                0x14
            ) << 32;
    }

    if (!base)
        return "BAR0 unassigned.";

    /*
     * Ethernet register reads require
     * PCI memory decoding.
     */

    if (!wifi &&
        !(cfg(find.key, 4) & 2))
        return "PCI memory decoding disabled.";

    return bar_page_test(
        base,
        wifi ? 0 : status
    );
}

/* VirtualBox PIIX4 only: do not guess ACPI ports on physical devices. */
struct Power12 {bool vbox;unsigned pm;};
static void detect_power12(Pci dev,void *ctx)
{
    struct Power12 *p=ctx;
    if(dev.id==0xcafe80eeu)p->vbox=true;
    if(dev.id==0x71138086u)p->pm=cfg(dev.key,0x40)&0xffc0u;
}
bool power12(bool reboot)
{
    if(reboot){
        for(unsigned i=0;i<100000;i++){
            if(inb(0x64)&2)continue;
            outb(0x64,0xfe);return true;
        }
        return false;
    }
    struct Power12 p={0};
    pci_walk(detect_power12,&p);
    if(!p.vbox || p.pm!=0x4000)return false;
    outw(0x4004,0x3400);
    return true;
}

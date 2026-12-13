#include "ce.h"
#include "../../../mm/pmm.h"

/* ======================================================
 * NULL OS ATH10K COPY ENGINE
 * ====================================================== */

enum {
    N = 16,
    BLOCK = 256
};


/* ======================================================
 * HARDWARE DESCRIPTOR FORMAT
 * ====================================================== */

typedef struct {
    uint32_t addr;

    uint16_t len;

    uint16_t flags;

} Desc;

_Static_assert(
    sizeof(Desc) == 8 &&
    offsetof(Desc, flags) == 6,
    "Invalid CE descriptor layout"
);


/* ======================================================
 * RESERVED TRANSFER MEMORY
 *
 * 4096-byte aligned.
 * Explicitly initialized .data storage.
 * ====================================================== */

static _Alignas(4096) struct {
    uint8_t data[N][BLOCK];

    volatile Desc ring[N];

} pool __attribute__((
    section(".data")
)) = {0};


/* ======================================================
 * CIRCULAR QUEUE
 * ====================================================== */

static unsigned advance(unsigned index)
{
    return (index + 1) % N;
}


/* ======================================================
 * SUBMIT TRANSFER DESCRIPTOR
 * ====================================================== */

static bool put(
    unsigned *tail,
    unsigned head,
    const uint8_t *source,
    size_t length
)
{
    unsigned index = *tail;

    /*
     * Reject invalid transfers.
     */

    if (!source ||
        !length ||
        length > BLOCK)
        return false;

    /*
     * Leave one entry empty to distinguish a
     * full queue from an empty queue.
     */

    if (advance(index) == head)
        return false;

    /*
     * Stage payload in reserved memory.
     */

    for (size_t j = 0; j < length; j++)
        pool.data[index][j] = source[j];

    /*
     * Prepare descriptor.
     *
     * The current kernel uses identity-mapped
     * low memory for these static buffers.
     */

    pool.ring[index].addr =
        (uint32_t)(uintptr_t)pool.data[index];

    pool.ring[index].len =
        (uint16_t)length;

    pool.ring[index].flags = 0;

    *tail = advance(index);

    return true;
}


/* ======================================================
 * COPY ENGINE SELF-TEST
 * ====================================================== */

const char *ce_test(CeStats *stats)
{
    if (!stats)
        return "Missing counters.";

    *stats = (CeStats){0};


    /* ==================================================
     * LOAD EMBEDDED FIRMWARE
     * ================================================== */

    AthBundle bundle;

    const char *error =
        ath9377_load(&bundle);

    if (error)
        return error;

    if (!bundle.image.n ||
        !bundle.otp.n ||
        !bundle.board.n)
        return "Missing image, OTP or matching board.";


    /* ==================================================
     * VERIFY MEMORY RESERVATION
     * ================================================== */

    struct pmm_stats memory;

    uintptr_t base = (uintptr_t)&pool;

    if (!pmm_get_stats(&memory))
        return "Physical memory manager unavailable.";

    if (base + sizeof pool > memory.protected_end)
        return "CE pool outside protected memory.";

    if (base + sizeof pool > 0x40000000ull)
        return "CE pool outside identity memory.";

    if (base & 4095)
        return "CE pool alignment failed.";

    if ((uintptr_t)pool.ring & 7)
        return "Descriptor ring alignment failed.";


    /* ==================================================
     * INITIALIZE QUEUE
     * ================================================== */

    unsigned head = 0;

    unsigned tail = 0;

    AthBlob blobs[] = {
        bundle.image,
        bundle.otp,
        bundle.board
    };


    /* ==================================================
     * INVALID LENGTH TEST
     * ================================================== */

    if (put(
        &tail,
        head,
        bundle.image.p,
        0
    )) {

        return "Zero-length descriptor accepted.";
    }

    if (put(
        &tail,
        head,
        bundle.image.p,
        BLOCK + 1
    )) {

        return "Oversized descriptor accepted.";
    }


    /* ==================================================
     * TRANSFER LOOP
     * ================================================== */

    for (unsigned b = 0; b < 3; b++) {

        AthBlob source = blobs[b];

        size_t sent = 0;

        size_t done = 0;

        while (done < source.n) {

            /*
             * Fill available queue entries.
             */

            while (
                sent < source.n &&
                advance(tail) != head
            ) {

                size_t length =
                    source.n - sent;

                if (length > BLOCK)
                    length = BLOCK;

                if (!put(
                    &tail,
                    head,
                    source.p + sent,
                    length
                )) {

                    return "Enqueue failed.";
                }

                if (!tail)
                    stats->wraps++;

                sent += length;
            }


            /*
             * Verify queue overflow protection.
             */

            if (advance(tail) == head &&
                put(
                    &tail,
                    head,
                    source.p,
                    1
                )) {

                return "Full ring accepted a descriptor.";
            }

            if (head == tail)
                return "Ring stalled.";


            /* ==========================================
             * SOFTWARE DEVICE SIMULATION
             *
             * The CPU consumes each descriptor instead
             * of issuing a physical device transfer.
             * ========================================== */

            Desc descriptor =
                pool.ring[head];

            size_t expected =
                source.n - done;

            if (expected > BLOCK)
                expected = BLOCK;


            /*
             * Verify descriptor contents.
             */

            if (descriptor.addr !=
                (uintptr_t)pool.data[head])
                return "Descriptor address mismatch.";

            if (descriptor.len != expected)
                return "Descriptor length mismatch.";

            if (descriptor.flags)
                return "Unexpected descriptor flags.";


            /*
             * Verify every transferred byte.
             */

            const volatile uint8_t *data =
                (const volatile uint8_t *)
                (uintptr_t)descriptor.addr;

            for (
                size_t j = 0;
                j < expected;
                j++
            ) {

                if (data[j] != source.p[done + j])
                    return "Payload mismatch.";
            }


            /*
             * Complete the descriptor.
             */

            done += expected;

            stats->bytes += expected;

            stats->descriptors++;

            head = advance(head);
        }

        if (head != tail)
            return "Ring did not drain.";
    }

    return 0;
}

#include "bmi.h"
struct BmiCheck { unsigned head,tail,frames; };
static bool bmi_loop(const uint8_t *p,unsigned n,void *ctx){
    struct BmiCheck *t=ctx;
    if(n<8 || n>256 || (n&3) || !put(&t->tail,t->head,p,n)) return false;
    Desc r=pool.ring[t->head];
    if(r.len!=n || r.flags || r.addr!=(uintptr_t)pool.data[t->head]) return false;
    for(unsigned i=0;i<n;i++) if(pool.data[t->head][i]!=p[i]) return false;
    t->head=advance(t->head);t->frames++;
    return true;
}
unsigned bmi_check(void){
    AthBundle a;
    struct BmiCheck t={0};
    if(ath9377_load(&a) || !bmi_stream(a.otp,bmi_loop,&t) ||
       !bmi_stream(a.image,bmi_loop,&t)) return 0;
    return t.head==t.tail?t.frames:0;
}

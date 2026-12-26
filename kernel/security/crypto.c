#include "crypto.h"

static const uint32_t K[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,
    0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,
    0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,
    0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,
    0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,
    0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,
    0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,
    0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,
    0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
};

void crypto_wipe(void *data, unsigned size)
{
    volatile uint8_t *p = data;

    while (size--)
        *p++ = 0;
}

bool crypto_equal(
    const uint8_t *a,
    const uint8_t *b,
    unsigned size
)
{
    uint8_t diff = 0;

    for (unsigned i = 0; i < size; ++i)
        diff |= a[i] ^ b[i];

    return diff == 0;
}

static uint32_t rotr(uint32_t x, unsigned n)
{
    return (x >> n) | (x << (32u - n));
}

static void sha_init(uint32_t s[8])
{
    static const uint32_t initial[8] = {
        0x6a09e667,0xbb67ae85,
        0x3c6ef372,0xa54ff53a,
        0x510e527f,0x9b05688c,
        0x1f83d9ab,0x5be0cd19
    };

    for (unsigned i = 0; i < 8; ++i)
        s[i] = initial[i];
}

static void sha_block(
    uint32_t s[8],
    const uint8_t data[64]
)
{
    uint32_t w[64];

    for (unsigned i = 0; i < 16; ++i) {
        unsigned j = i * 4;

        w[i] = ((uint32_t)data[j] << 24) |
               ((uint32_t)data[j+1] << 16) |
               ((uint32_t)data[j+2] << 8) |
               data[j+3];
    }

    for (unsigned i = 16; i < 64; ++i) {
        uint32_t a = w[i-15];
        uint32_t b = w[i-2];

        w[i] = w[i-16] +
               (rotr(a,7)^rotr(a,18)^(a>>3)) +
               w[i-7] +
               (rotr(b,17)^rotr(b,19)^(b>>10));
    }

    uint32_t a=s[0], b=s[1], c=s[2], d=s[3];
    uint32_t e=s[4], f=s[5], g=s[6], h=s[7];

    for (unsigned i = 0; i < 64; ++i) {
        uint32_t t1 =
            h + (rotr(e,6)^rotr(e,11)^rotr(e,25)) +
            ((e&f)^(~e&g)) + K[i] + w[i];

        uint32_t t2 =
            (rotr(a,2)^rotr(a,13)^rotr(a,22)) +
            ((a&b)^(a&c)^(b&c));

        h=g;
        g=f;
        f=e;
        e=d+t1;
        d=c;
        c=b;
        b=a;
        a=t1+t2;
    }

    s[0]+=a;
    s[1]+=b;
    s[2]+=c;
    s[3]+=d;
    s[4]+=e;
    s[5]+=f;
    s[6]+=g;
    s[7]+=h;

    crypto_wipe(w, sizeof(w));
}

/* Final block after a 64-byte HMAC prefix.
 * Internal messages are at most 32 bytes.
 */
static void finish(
    const uint32_t prefix[8],
    const uint8_t *data,
    unsigned length,
    uint8_t out[32]
)
{
    uint32_t s[8];
    uint8_t block[64];

    for (unsigned i = 0; i < 8; ++i)
        s[i] = prefix[i];

    for (unsigned i = 0; i < 64; ++i)
        block[i] = 0;

    for (unsigned i = 0; i < length; ++i)
        block[i] = data[i];

    block[length] = 0x80;

    unsigned bits = (64u + length) * 8u;

    block[62] = (uint8_t)(bits >> 8);
    block[63] = (uint8_t)bits;

    sha_block(s, block);

    for (unsigned i = 0; i < 32; ++i)
        out[i] = (uint8_t)(
            s[i/4] >> (24u - 8u*(i%4))
        );

    crypto_wipe(s, sizeof(s));
    crypto_wipe(block, sizeof(block));
}

static void hmac(
    const uint32_t inner[8],
    const uint32_t outer[8],
    const uint8_t *data,
    unsigned size,
    uint8_t out[32]
)
{
    uint8_t tmp[32];

    finish(inner, data, size, tmp);
    finish(outer, tmp, sizeof(tmp), out);

    crypto_wipe(tmp, sizeof(tmp));
}

bool crypto_derive(
    const char *password,
    const uint8_t salt[16],
    uint8_t hash[32]
)
{
    if (!password || !salt || !hash)
        return false;

    unsigned length = 0;

    while (password[length]) {
        if (length == 64)
            return false;

        ++length;
    }

    uint8_t block[64], input[20], u[32];
    uint32_t inner[8], outer[8];

    for (unsigned i = 0; i < 64; ++i) {
        uint8_t key = i < length ?
                      (uint8_t)password[i] : 0;

        block[i] = key ^ 0x36;
    }

    sha_init(inner);
    sha_block(inner, block);

    for (unsigned i = 0; i < 64; ++i)
        block[i] ^= 0x36 ^ 0x5c;

    sha_init(outer);
    sha_block(outer, block);

    for (unsigned i = 0; i < 16; ++i)
        input[i] = salt[i];

    input[16] = 0;
    input[17] = 0;
    input[18] = 0;
    input[19] = 1;

    hmac(inner, outer, input, sizeof(input), u);

    for (unsigned i = 0; i < 32; ++i)
        hash[i] = u[i];

    for (unsigned round = 1;
         round < CRYPTO_ROUNDS;
         ++round) {

        hmac(inner, outer, u, sizeof(u), u);

        for (unsigned i = 0; i < 32; ++i)
            hash[i] ^= u[i];
    }

    crypto_wipe(block, sizeof(block));
    crypto_wipe(input, sizeof(input));
    crypto_wipe(u, sizeof(u));
    crypto_wipe(inner, sizeof(inner));
    crypto_wipe(outer, sizeof(outer));

    return true;
}

bool crypto_random_salt(uint8_t salt[16])
{
    uint32_t a=1, b, c=0, d;

    __asm__ volatile (
        "cpuid"
        : "+a"(a), "=b"(b), "+c"(c), "=d"(d)
    );

    /* Check hardware RDRAND support. */
    if (!(c & (1u << 30)))
        return false;

    for (unsigned i = 0; i < 16; i += 8) {
        uint64_t value = 0;
        unsigned char ok = 0;

        for (unsigned attempt = 0;
             attempt < 32 && !ok;
             ++attempt) {

            __asm__ volatile (
                "rdrand %0; setc %1"
                : "=r"(value), "=qm"(ok)
                :
                : "cc"
            );
        }

        if (!ok) {
            crypto_wipe(salt, 16);
            return false;
        }

        for (unsigned j = 0; j < 8; ++j)
            salt[i+j] = (uint8_t)(value >> (8*j));

        crypto_wipe(&value, sizeof(value));
    }

    return true;
}
/* General SHA-256, independent of the HMAC-specific finish() above. */
void sha713(const uint8_t *p,unsigned size,uint8_t out[32])
{
    uint64_t bits=(uint64_t)size*8;
    uint32_t state[8];
    uint8_t tail[128]={0};
    sha_init(state);
    while(size>=64){sha_block(state,p);p+=64;size-=64;}
    for(unsigned i=0;i<size;i++) tail[i]=p[i];
    tail[size]=0x80;
    unsigned n=size<56?64:128;
    for(unsigned i=0;i<8;i++) tail[n-1-i]=(uint8_t)(bits>>(8*i));
    sha_block(state,tail);
    if(n==128) sha_block(state,tail+64);
    for(unsigned i=0;i<32;i++) out[i]=(uint8_t)(state[i/4]>>(24-8*(i%4)));
}

/* Public password salts only. Never substitute this for TLS randomness.
 * Mix the timing of interactive input, never the actual key values. */
static uint8_t timing_state[32] __attribute__((section(".data")))={0};
static unsigned samples __attribute__((section(".data")))=0;
void account_key_timing(void)
{
    uint32_t lo,hi;
    __asm__ volatile("rdtsc":"=a"(lo),"=d"(hi));
    uint8_t input[40];
    for(unsigned i=0;i<32;i++) input[i]=timing_state[i];
    for(unsigned i=0;i<4;i++){
        input[32+i]=lo>>(8*i);
        input[36+i]=hi>>(8*i);
    }
    sha713(input,sizeof input,timing_state);
    if(samples<3) samples++;
}
bool account_salt(uint8_t salt[16])
{
    if(crypto_random_salt(salt)) return true;
    if(samples<3) return false;
    account_key_timing();
    for(unsigned i=0;i<16;i++) salt[i]=timing_state[i];
    return true;
}

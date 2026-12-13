#pragma once

#include "net.h"
#include "legacy.h"

typedef uint32_t IP;

typedef struct {
    IP ip;

    uint8_t mac[6];

    uint64_t until;
} Neighbor;

typedef struct {
    IP ip;
    IP mask;
    IP gw;
    IP dns;
    IP server;

    uint32_t life;
    uint32_t t1;
    uint32_t t2;
} Lease;

typedef struct {
    Lease lease;

    Neighbor arp[8];

    uint64_t expires;

    uint64_t tx;
    uint64_t rx;

    uint64_t txbytes;
    uint64_t rxbytes;

    uint64_t failed;
    uint64_t acks;

    const char *state;

    bool up;
} Network;

extern Network net4;

void net_poll(void);

void net_start(void);

void net_stop(void);

void net_renew(void);

const char *net_ping(
    IP destination,
    uint64_t *ticks
);

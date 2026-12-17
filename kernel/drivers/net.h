#pragma once

#include <stdint.h>
#include <stdbool.h>

typedef struct {
    uint32_t key;
    uint32_t id;
    uint16_t kind;
} Pci;

typedef void (*PciVisit)(Pci, void *);

void pci_walk(PciVisit visit, void *ctx);

const char *wifi_name(Pci device);
typedef struct {
    uint32_t subsystem;

    uint8_t revision;

    uint64_t bar0;
} QcaInfo;

bool qca9377_read(
    Pci device,
    QcaInfo *info
);


const char *eth_up(void);

const uint8_t *eth_mac(void);

bool eth_link(void);

bool eth_send(
    const uint8_t *data,
    unsigned size
);

unsigned eth_recv(
    uint8_t *out,
    unsigned capacity
);

void eth_stop(void);
bool power12(bool reboot);

#pragma once
#include "ipv4.h"

/* Blocking, shell context with PIT enabled; one transaction per call.
 * NULL means success. Both functions set *used to received bytes. */
const char *inet_udp_exchange(IP remote, uint16_t port,
    const uint8_t *query, unsigned length, uint8_t *out, unsigned cap, unsigned *used);
const char *inet_tcp_exchange(IP remote, uint16_t port,
    const uint8_t *query, unsigned length, uint8_t *out, unsigned cap, unsigned *used);
const char *inet_resolve(const char *host, IP *address);
const char *inet_http_head(const char *host, IP *remote, const char **summary);

/* Three concurrent one-shot TCP clients plus one legacy transaction.
 * Shell context only; the caller keeps out[] alive until close. The request
 * is copied. Construction may block for ARP. Pump until socket_done() is true.
 * No listeners, server sockets, streams, TLS, or user-mode ABI here. */
#define INET_CLIENTS 3u
const char *socket_start(unsigned slot, IP remote,uint16_t port,
    const uint8_t *query,unsigned length,uint8_t *out,unsigned cap);
void socket_pump(void);
bool socket_done(unsigned slot,unsigned *received,const char **error);
void socket_close(unsigned slot);
unsigned socket_count(void);

#include <stddef.h>
const char *stream12_open(IP addr);
void stream12_close(void);
int stream12_send(void *,const unsigned char *,size_t);
int stream12_recv(void *,unsigned char *,size_t);

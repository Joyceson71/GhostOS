#ifndef GHOST_NET_H
#define GHOST_NET_H
#include <stdint.h>
int net_init(void);
void net_poll(void);
void net_status(void);
void net_ping(void);
void net_udp(const char *message);
int net_test(void);
#endif

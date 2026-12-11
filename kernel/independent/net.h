#ifndef GHOST_NET_H
#define GHOST_NET_H
#include <stdint.h>
int net_init(void);
void net_poll(void);
void net_status(void);
void net_ping(void);
void net_udp(const char *message);
int net_test(void);
void net_dhcp(void);
void net_dns(void);
void net_http(void);
struct process;
int64_t net_call(struct process *,uint64_t n,uint64_t a,uint64_t b,uint64_t c);
void net_finish(struct process *);
int net_socket_test(void);
void net_firewall(unsigned mode);
#endif

#ifndef GHOST_NETDEV_H
#define GHOST_NETDEV_H
#include <stdint.h>
#define NET_FRAME_MAX 1514u
struct net_device {
    uint8_t mac[6];
    int (*send)(const uint8_t *,unsigned);
    int (*receive)(uint8_t *,unsigned);
};
int virtio_net_init(struct net_device *out);
#endif

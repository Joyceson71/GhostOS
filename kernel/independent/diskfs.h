#ifndef GHOST_DISKFS_H
#define GHOST_DISKFS_H
#include <stdint.h>
/* 0: no usable volume, 1: empty prepared volume, 2: restored snapshot. */
int diskfs_mount(unsigned,const uint8_t *);
int diskfs_writable(void);
const char *diskfs_backend(void);
int diskfs_sync(void);
unsigned diskfs_state(void);
uint64_t diskfs_generation(void);
#endif

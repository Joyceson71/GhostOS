#ifndef GHOST_BLOCK_H
#define GHOST_BLOCK_H
#include <stdint.h>
#define BLOCK_SIZE 512
int block_init(void);
unsigned block_pci_count(void);
uint64_t block_capacity(void);
int block_writable(void);
int block_read_many(uint64_t,unsigned,uint8_t *);
int block_write_many(uint64_t,unsigned,const uint8_t *);
int block_read(uint64_t sector,uint8_t *data);
int block_write(uint64_t sector,const uint8_t *data);
int block_flush(void);
#endif

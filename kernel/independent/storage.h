#ifndef GHOST_STORAGE_H
#define GHOST_STORAGE_H
#include <stdint.h>
enum storage_id {ST_VIRTIO,ST_USB,ST_NVME,ST_AHCI,ST_COUNT};
int storage_find(const char *);
uint64_t storage_capacity(unsigned);
int storage_read(unsigned,uint64_t,uint8_t *);
void storage_scan(void);
void storage_status(void);
int storage_sector(unsigned,uint64_t);
int gpt_list(unsigned);
int gpt_sector(unsigned,unsigned,uint64_t);
int storage_test(void);
uint32_t storage_crc(const uint8_t *,unsigned);
int nvme_init(void);
int nvme_lab_init(unsigned);
int nvme_dma_fault_test(void);
int nvme_dma_map_test(void);
int nvme_dma_alloc_test(void);
int nvme_dma_scatter_test(void);
int nvme_recovery_test(void);
uint64_t nvme_capacity(void);
int nvme_read(uint64_t,uint8_t *);
int nvme_read_many(uint64_t,unsigned,uint8_t *);
int nvme_write_many(uint64_t,unsigned,const uint8_t *);
int nvme_writable(void);
int nvme_flush(void);
int storage_ghost_partition(unsigned,const uint8_t *,uint64_t *,uint64_t *);
int ahci_init(void);
uint64_t ahci_capacity(void);
int ahci_read(uint64_t,uint8_t *);
#endif

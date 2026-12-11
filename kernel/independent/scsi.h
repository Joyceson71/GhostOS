#ifndef GHOST_SCSI_H
#define GHOST_SCSI_H
#include <stdint.h>
struct usb_bulk_disk {unsigned configuration,interface,in,out,in_packet,out_packet;};
int usb_bulk_parse(const uint8_t *,unsigned,struct usb_bulk_disk *);
typedef int (*bulk_io)(int in,uint8_t *data,unsigned len);
int scsi_attach(bulk_io io);
void scsi_detach(void);
uint64_t scsi_capacity(void);
int scsi_read(uint64_t lba,uint8_t *data);
int scsi_test(void);
#endif

#ifndef GHOST_USB_H
#define GHOST_USB_H
#include <stdint.h>
struct usb_hid {unsigned protocol,interface,endpoint,packet,interval,configuration;};
int usb_parse(const uint8_t *p,unsigned n,struct usb_hid *out);
int usb_test(void);
int usb_init(void);
int usb_lab_init(unsigned);
int usb_lab_isolated(void);
#ifdef GHOST_HW_LAB
int usb_halt_test(void);
#endif
int usb_dma_fault_test(void);
int usb_dma_alloc_test(void);
void usb_poll(void);
void usb_status(void);
#endif

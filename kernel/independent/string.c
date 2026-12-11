/* Freestanding compiler runtime primitives; no hosted libc dependency. */
#include <stddef.h>
void *memset(void *dst,int value,size_t n) {
    volatile unsigned char *p=dst;
    while(n--)*p++=(unsigned char)value;
    return dst;
}
void *memcpy(void *dst,const void *src,size_t n) {
    volatile unsigned char *d=dst;
    const unsigned char *s=src;
    while(n--)*d++=*s++;
    return dst;
}
void *memmove(void *dst,const void *src,size_t n) {
    volatile unsigned char *d=dst;
    const unsigned char *s=src;
    if((__UINTPTR_TYPE__)d<(__UINTPTR_TYPE__)s)while(n--)*d++=*s++;
    else while(n){n--;d[n]=s[n];}
    return dst;
}

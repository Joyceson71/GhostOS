#include <string.h>
#include <stdint.h>
void *memcpy(void *d,const void *s,size_t n){unsigned char *p=d;const unsigned char *q=s;while(n--)*p++=*q++;return d;}
void *memmove(void *d,const void *s,size_t n){unsigned char *p=d;const unsigned char *q=s;if((uintptr_t)p<(uintptr_t)q){while(n--)*p++=*q++;}else while(n){--n;p[n]=q[n];}return d;}
void *memset(void *d,int c,size_t n){unsigned char *p=d;while(n--)*p++=(unsigned char)c;return d;}
int memcmp(const void *a,const void *b,size_t n){const unsigned char *p=a,*q=b;while(n--){if(*p!=*q)return *p-*q;p++;q++;}return 0;}
size_t strlen(const char *s){size_t n=0;while(s[n])n++;return n;}
size_t strnlen(const char *s,size_t m){size_t n=0;while(n<m&&s[n])n++;return n;}
int strcmp(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return (unsigned char)*a-(unsigned char)*b;}
int strncmp(const char *a,const char *b,size_t n){while(n){if(*a!=*b)return (unsigned char)*a-(unsigned char)*b;if(!*a)return 0;a++;b++;n--;}return 0;}
char *strcpy(char *d,const char *s){char *p=d;while((*p++=*s++)){}return d;}
char *strncpy(char *d,const char *s,size_t n){char *p=d;while(n&&*s){*p++=*s++;n--;}while(n--)*p++=0;return d;}
char *strchr(const char *s,int c){for(;;s++){if((unsigned char)*s==(unsigned char)c)return (char *)s;if(!*s)return 0;}}

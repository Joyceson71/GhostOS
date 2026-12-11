#include <ghost.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
static uintptr_t heap_base;
#define BASE heap_base
#define CAP (32UL*4096)
struct block {size_t size,used;};
_Static_assert(sizeof(struct block)==16,"alignment");
static size_t end;
static struct block *at(size_t off){return (struct block *)(BASE+off);}
static struct block *find(void *p){
    for(size_t i=0;i<end;){struct block *b=at(i);if((void *)(b+1)==p&&b->used)return b;i+=sizeof *b+b->size;}
    return 0;
}
void *malloc(size_t n){
    if(!heap_base){long r=ghost_syscall(41,0,0,0);if(r<0){errno=ENOMEM;return 0;}heap_base=(uintptr_t)r;}
    if(!n)n=1;
    if(n>CAP-sizeof(struct block)){errno=ENOMEM;return 0;}
    n=(n+15)&~(size_t)15;
    for(size_t i=0;i<end;){
        struct block *b=at(i);
        if(!b->used&&b->size>=n){
            if(b->size>=n+32){struct block *q=(struct block *)((char *)(b+1)+n);q->size=b->size-n-16;q->used=0;b->size=n;}
            b->used=1;return b+1;
        }
        i+=16+b->size;
    }
    if(n+16>CAP-end){errno=ENOMEM;return 0;}
    size_t next=end+n+16;
    if(ghost_syscall(41,(next+4095)/4096,0,0)<0){errno=ENOMEM;return 0;}
    struct block *b=at(end);b->size=n;b->used=1;end=next;return b+1;
}
void free(void *p){
    if(!p)return;
    struct block *b=find(p);if(!b)return;
    b->used=0;
    for(size_t i=0;i<end;){
        b=at(i);size_t next=i+16+b->size;
        if(!b->used&&next<end&&!at(next)->used){b->size+=16+at(next)->size;continue;}
        i=next;
    }
}
void *calloc(size_t n,size_t s){if(s&&n>SIZE_MAX/s){errno=ENOMEM;return 0;}size_t z=n*s;void *p=malloc(z);if(p)memset(p,0,z);return p;}
void *realloc(void *p,size_t n){if(!p)return malloc(n);if(!n){free(p);return 0;}struct block *b=find(p);if(!b){errno=EINVAL;return 0;}if(n<=b->size)return p;void *q=malloc(n);if(q){memcpy(q,p,b->size);free(p);}return q;}

/* Sparse heap-only KASAN shadow. Compiler callbacks check allocator
 * addresses before access; untracked static, firmware and MMIO ranges
 * are intentionally outside this initial instrumented heap domain. */
#include "kasan.h"
#ifdef GHOST_KASAN
#define PAGE 4096u
#define LIMIT 0x40000000u
#define LOW 0x1000000u
#define SLABS 32u
#define FREED 1u
#define LIVE 2u
#define SLAB_BASE 3u
#define BAD 0xffu
static uint8_t frame_state[LIMIT/PAGE];
static uint8_t shadow[SLABS][PAGE/8];
static void set(uint8_t *p,uint8_t v){__atomic_store_n(p,v,__ATOMIC_RELEASE);}
static uint8_t get(const uint8_t *p){return __atomic_load_n(p,__ATOMIC_ACQUIRE);}
void kasan_page_live(uintptr_t p){set(&frame_state[p/PAGE],LIVE);}
void kasan_page_dead(uintptr_t p){set(&frame_state[p/PAGE],FREED);}
void kasan_slab_page(uintptr_t p,unsigned i){
    for(unsigned j=0;j<PAGE/8;j++)set(&shadow[i][j],BAD);
    set(&frame_state[p/PAGE],SLAB_BASE+i);
}
void kasan_slab_live(unsigned i,unsigned off,unsigned n){
    for(unsigned j=0;j<n/8;j++)set(&shadow[i][off/8+j],0);
    if(n%8)set(&shadow[i][off/8+n/8],n%8);
}
void kasan_slab_dead(unsigned i,unsigned off,unsigned n){
    for(unsigned j=off/8;j<(off+n+7)/8;j++)set(&shadow[i][j],BAD);
}
static unsigned valid(uintptr_t a,uintptr_t n){
    if(!n)return 1;
    if(n-1>UINTPTR_MAX-a)return 0;
    uintptr_t end=a+n-1;
    if(a>=LIMIT||end<LOW)return 1;
    if(a<LOW)a=LOW;
    if(end>=LIMIT)end=LIMIT-1;
    for(;;){
        unsigned state=get(&frame_state[a/PAGE]);
        if(state==FREED)return 0;
        uintptr_t last=a|(PAGE-1u);if(last>end)last=end;
        if(state>=SLAB_BASE){
            if(state>=SLAB_BASE+SLABS)return 0;
            for(uintptr_t q=a;;){
                uintptr_t stop=q|7u;if(stop>last)stop=last;
                unsigned v=get(&shadow[state-SLAB_BASE][(q%PAGE)/8]);
                if(v&&(v>7||stop%8>=v))return 0;
                if(stop==last)break;
                q=stop+1;
            }
        }
        if(last==end)return 1;
        a=last+1;
    }
}
static void check(uintptr_t a,uintptr_t n,unsigned write,uintptr_t pc){
    if(!valid(a,n))kasan_panic(a,pc,n>UINT32_MAX?UINT32_MAX:(unsigned)n,write);
}
#define CHECK(S,N) \
void __asan_load##S##_noabort(uintptr_t a){check(a,N,0,(uintptr_t)__builtin_return_address(0));} \
void __asan_store##S##_noabort(uintptr_t a){check(a,N,1,(uintptr_t)__builtin_return_address(0));}
CHECK(1,1)
CHECK(2,2)
CHECK(4,4)
CHECK(8,8)
CHECK(16,16)
void __asan_handle_no_return(void){} /* No stack shadow in this mode. */
void __asan_loadN_noabort(uintptr_t a,uintptr_t n){check(a,n,0,(uintptr_t)__builtin_return_address(0));}
void __asan_storeN_noabort(uintptr_t a,uintptr_t n){check(a,n,1,(uintptr_t)__builtin_return_address(0));}
#endif

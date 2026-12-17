#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include "spin_guard.h"
static struct spin_guard guard;
static unsigned counter,inside;
static void *worker(void *unused){
    (void)unused;
    for(unsigned i=0;i<20000;i++){
        spin_guard_lock(&guard);
        assert(!inside);inside=1;
        counter++;
        inside=0;
        spin_guard_unlock(&guard);
    }
    return 0;
}
int main(void){
    pthread_t threads[8];
    for(unsigned i=0;i<8;i++)assert(!pthread_create(&threads[i],0,worker,0));
    for(unsigned i=0;i<8;i++)assert(!pthread_join(threads[i],0));
    assert(counter==160000&&!inside&&!guard.held);
    puts("Spin guard: 160000 serialized updates from eight threads PASS");
}

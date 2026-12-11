#include <ghost.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
static volatile unsigned char big[9000];
static const unsigned char text[5000] __attribute__((used))={[0]=9,[4095]=7,[4096]=8,[4999]=3};
static void check(int ok){if(!ok)exit(1);}
int main(int argc,char **argv){
    check(ghost_syscall(GHOST_ABI_QUERY,0,0,0)==GHOST_ABI_REVISION);
    check(argc==2&&!strcmp(argv[1],"wide"));
    const volatile unsigned char *t=text;
    check(t[0]==9&&t[4095]==7&&t[4096]==8&&t[4999]==3);
    for(unsigned i=0;i<sizeof big;i++)check(!big[i]);
    for(unsigned i=0;i<sizeof big;i++)big[i]=(unsigned char)i;
    for(unsigned i=0;i<sizeof big;i++)check(big[i]==(unsigned char)i);
    /* Read syscall across the static data page boundary. */
    uintptr_t edge=(((uintptr_t)big+4096)&~4095ULL)-2;
    check(ghost_syscall(1,edge,4,0)==*(volatile unsigned char *)edge+*(volatile unsigned char *)(edge+1)+*(volatile unsigned char *)(edge+2)+*(volatile unsigned char *)(edge+3));
    char *p=malloc(5000);check(p!=0);memset(p,42,5000);check(p[4999]==42);free(p);
    check(printf("Wide ELF code data BSS PASS %u\n",(unsigned)sizeof big)>0);
    return 0;
}

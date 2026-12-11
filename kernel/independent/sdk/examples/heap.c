#include <ghost.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <stdint.h>
static void check(int ok){if(!ok)exit(1);}
int main(int argc,char **argv){
    check(argc==2&&!strcmp(argv[1],"heap"));
    char *p=malloc(5000),*q=calloc(32,4);
    check(p&&q&&!((uintptr_t)p&15)&&!((uintptr_t)q&15));
    for(unsigned i=0;i<128;i++)check(q[i]==0);
    memset(p,'X',5000);p[4999]='Z';
    char *r=realloc(p,9000);
    check(r&&r[0]=='X'&&r[4999]=='Z');
    free(r);free(q);
    r=malloc(14000);check(r==p);free(r);
    check(!calloc(SIZE_MAX,2)&&errno==ENOMEM);
    check(!malloc(131073)&&errno==ENOMEM);
    char word[12]="abcdef";
    memmove(word+1,word,6);check(!memcmp(word,"aabcdef",7));
    strcpy(word,"hello");check(strlen(word)==5&&strchr(word,'l')==word+2&&atoi("-42")==-42);
    static const char msg[]="GhostLibC heap and strings PASS\n";
    check(ghost_syscall(21,(uintptr_t)msg,sizeof msg-1,0)==sizeof msg-1);
    return 0;
}

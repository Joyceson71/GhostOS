#include <ghost.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <errno.h>
#include <unistd.h>
static void check(int ok){if(!ok)exit(1);}
int main(int argc,char **argv){
    check(argc==2&&!strcmp(argv[1],"files"));
    FILE *f=fopen("/tmp/sdkfile","w+");check(f!=0);
    check(fprintf(f,"%s %d\n","native",34)==10);
    check(!fflush(f)&&!fseek(f,0,SEEK_SET));
    char *p=malloc(512);check(p!=0);
    check(fread(p,1,10,f)==10&&!memcmp(p,"native 34\n",10));
    check(!fread(p,1,1,f)&&feof(f)&&!ferror(f));
    check(!fclose(f)&&!unlink("/tmp/sdkfile"));free(p);
    int pipefd[2];check(!ghost_pipe(pipefd));
    check(read(pipefd[0],argv[1],1)==-1&&errno==EAGAIN);
    check(write(pipefd[1],"ok",2)==2&&!close(pipefd[1]));
    char buf[2];check(read(pipefd[0],buf,2)==2&&!memcmp(buf,"ok",2));
    check(!read(pipefd[0],buf,1)&&!close(pipefd[0]));
    check(puts("GhostLibC stdio and pipes PASS")>=0);
    return 0;
}

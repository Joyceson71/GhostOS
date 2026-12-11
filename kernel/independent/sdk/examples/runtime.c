#include <ghost.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <errno.h>
#include <stdint.h>
static void check(int ok){if(!ok)exit(1);}
int main(int argc,char **argv){
    check(argc==3&&!strcmp(argv[0],"/tmp/mpcheck")&&!strcmp(argv[1],"alpha")&&!strcmp(argv[2],"beta")&&!argv[3]);
    check(getenv("MODE")&&!strcmp(getenv("MODE"),"test")&&getenv("USER")&&!strcmp(getenv("USER"),"jd"));
    check(!getenv("ABSENT")&&environ[2]==0&&ghost_argument==0);
    check(!setenv("MODE","changed",1)&&!strcmp(getenv("MODE"),"changed"));
    check(!setenv("MODE","wrong",0)&&!strcmp(getenv("MODE"),"changed"));
    check(!setenv("EXTRA","yes",1)&&!strcmp(getenv("EXTRA"),"yes"));
    check(!unsetenv("USER")&&!getenv("USER")&&!strcmp(getenv("EXTRA"),"yes"));
    check(setenv("bad=name","x",1)==-1&&errno==EINVAL);
    check(printf("GhostLibC %s %d %u %x %c %%\n","PASS",-42,42u,42u,'!')==29);
    return 0;
}

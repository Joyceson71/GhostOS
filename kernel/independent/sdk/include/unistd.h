#ifndef GHOST_UNISTD_H
#define GHOST_UNISTD_H
#include <stddef.h>
#define GHOST_O_RDONLY 1
#define GHOST_O_WRONLY 2
#define GHOST_O_RDWR 3
#define GHOST_O_CREAT_EXCL 4
int open(const char *,unsigned);
int close(int);
long read(int,void *,size_t);
long write(int,const void *,size_t);
long lseek(int,long,int);
int unlink(const char *);
int getpid(void);
#define SEEK_SET 0
#endif

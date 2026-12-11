#ifndef GHOST_H
#define GHOST_H
#include <stdint.h>
#include <stddef.h>
#include "ghost_start.h"
#include "ghost_abi.h"
long ghost_syscall(uint64_t,uintptr_t,uintptr_t,uintptr_t);
extern uint64_t ghost_argument;
long ghost_spawn(const struct ghost_startup *);
long ghost_exec(const struct ghost_startup *);
long ghost_wait(unsigned,unsigned,uint32_t *);
int ghost_yield(void);
int ghost_pipe(int [2]);
int ghost_mkfifo(const char *);
int ghost_signal(unsigned,unsigned);
int ghost_getuid(void);
int ghost_setuid(unsigned);
long ghost_dlopen(const char *);
void *ghost_dlsym(unsigned,const char *);
#define GHOST_PROT_NONE 0u
#define GHOST_PROT_READ 1u
#define GHOST_PROT_RW 3u
int ghost_mprotect(void *,size_t,unsigned);
void *ghost_map_file(const char *);
void *ghost_map_shared(size_t);
long ghost_fork(void);
void *ghost_map_file_lazy(const char *);
void *ghost_named_map(const char *,size_t);
int ghost_named_unlink(const char *);
long ghost_memory_stat(unsigned);
#endif

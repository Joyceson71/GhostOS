#ifndef GHOST_IPC_H
#define GHOST_IPC_H
#include <stdint.h>
struct process;
#define IPC_SHARED 0x40006000ULL
#define IPC_FIRST 6
#define IPC_LAST 11
int ipc_open(void);
int ipc_join(struct process *p);
int ipc_close(void);
void ipc_finish(struct process *p);
/* Return 1 when the saved syscall frame is blocked, 0 for immediate result. */
int ipc_call(struct process *p,uint64_t number,uint64_t arg,uint64_t *result);
uintptr_t ipc_frame(void);
int ipc_test(void);
#endif

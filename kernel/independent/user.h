#ifndef GHOST_USER_H
#define GHOST_USER_H
#include <stdint.h>
#define USER_CODE 0x40000000ULL
#define USER_STACK 0x40002000ULL
#define USER_PAGE 4096ULL
struct process;
int user_access(const struct process *,uint64_t ptr,uint64_t len,int write);
int user_test(void);
_Noreturn void user_timer_dispatch(uint64_t *frame);
void user_syscall_entry(void);
void user_syscall_dispatch(uint64_t *frame);
_Noreturn void user_fault_dispatch(uint64_t *frame);
_Noreturn void user_leave(uint64_t result);
_Noreturn void user_test_fault(void);
#endif

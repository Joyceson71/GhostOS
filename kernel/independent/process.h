#ifndef GHOST_PROCESS_H
#define GHOST_PROCESS_H
#include <stdint.h>
#include <stddef.h>
#include "paging.h"
#include "vfs.h"
#define PROCESS_MAX 4
#define USER_DATA 0x40004000ULL
enum process_state { PROCESS_EMPTY, PROCESS_READY, PROCESS_RUNNING, PROCESS_SLEEPING, PROCESS_BLOCKED, PROCESS_EXITED, PROCESS_FAULTED };
struct process {
    unsigned pid;
    enum process_state state;
    struct user_space space;
    uintptr_t code,stack,data,entry;
    uint64_t status,fault_vector,fault_error,fault_address;
    unsigned syscalls;
    uint64_t context[20],wake_tick,sleep_start,sleep_elapsed,preemptions;
    unsigned context_ready,sleeps;
    unsigned ipc_member,ipc_blocks,ipc_wakes,gui_allowed,gui_kind,launch_app,net_allowed;
    char launch_path[64];
    struct file_desc fds[VFS_FDS];
};
int process_prepare(struct process *p,const uint8_t *code,size_t code_size,
                    const uint8_t *data,size_t data_size,uintptr_t entry);
struct elf_image;
int process_map_libraries(struct process *,const struct elf_image *,int);
int process_prepare_image(struct process *,const struct elf_image *);
int process_clone(struct process *,struct process *);
int process_release(struct process *p);
unsigned process_spawn_elf(const uint8_t *image,size_t size);
const struct process *process_lookup(unsigned pid);
int process_net_allow(unsigned pid,unsigned caps);
int process_run(unsigned pid,uint64_t arg);
int process_foreground(unsigned pid,uint64_t arg);
int process_reap(unsigned pid);
int process_test(void);
int process_schedule_test(void);
int user_resume_process(struct process *p);
int user_execute(struct process *p,uint64_t arg);
int process_gui_begin(const uint8_t *image,size_t size);
int process_workspace_begin(const uint8_t *image,size_t size);
int process_gui_request(struct process *p,uint64_t app,uint64_t ptr,uint64_t len);
unsigned process_gui_step(void);
void process_gui_end(void);
#endif

#ifndef GHOST_VFS_H
#define GHOST_VFS_H
#include <stdint.h>
#include <stddef.h>
#define VFS_FDS 4
#define VFS_PATH_MAX 63
#define VFS_NAME_MAX 30
#define VFS_IO_MAX 256
#define VFS_FIRST 12
#define VFS_LAST 20
#define VFS_FILE 1
#define VFS_DIR 2
struct file_desc { unsigned node,flags,offset; };
struct vfs_dirent { uint8_t type; char name[31]; };
struct process;
int vfs_init(void);
int64_t vfs_call(struct process *,uint64_t number,uint64_t a,uint64_t b,uint64_t c);
void vfs_finish(struct process *);
int vfs_test(void);
int vfs_clean(void);
#endif

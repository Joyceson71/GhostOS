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
/* Supervisor-only, bounded kernel-buffer operations. */
int vfs_kmkdir(const char *path);
int vfs_kcreate(const char *path,const uint8_t *bytes,unsigned size);
int vfs_kread(const char *path,uint8_t *bytes,unsigned capacity);
int vfs_klist(const char *path,unsigned *cursor,struct vfs_dirent *entry);
int vfs_kremove(const char *path);
/* Restricted AP process-mode descriptor table. */
struct ap_files { unsigned fd[VFS_FDS],uid; };
int ap_vfs_begin(void);
int ap_vfs_end(void);
int ap_vfs_inherit(struct ap_files *,const struct ap_files *);
void ap_vfs_finish(struct ap_files *);
int64_t ap_vfs_call(struct process *,struct ap_files *,uint64_t,uint64_t,uint64_t,uint64_t);
int ap_vfs_image(struct process *,const struct ap_files *,uint64_t,uint64_t,uint8_t *,unsigned);
int ap_vfs_kimage(const struct ap_files *,const char *,unsigned,uint8_t *,unsigned);
#endif

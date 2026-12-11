#ifndef GHOST_RAMFS_H
#define GHOST_RAMFS_H
#include "vfs.h"
#define RAMFS_NODES 16
#define RAMFS_FILE_MAX 16384
/* Node 1 is the root. Node 0 is invalid. Negative results are errno. */
int ramfs_init(void);
int ramfs_lookup(unsigned parent,const char *name);
int ramfs_create(unsigned parent,const char *name,unsigned type);
int ramfs_type(unsigned node);
int ramfs_ref(unsigned node,int delta);
int ramfs_read(unsigned node,unsigned offset,uint8_t *buf,unsigned len);
int ramfs_write(unsigned node,unsigned offset,const uint8_t *buf,unsigned len);
int ramfs_list(unsigned node,unsigned cursor,struct vfs_dirent *out,unsigned *next);
int ramfs_remove(unsigned node);
int ramfs_clean(void);
#endif

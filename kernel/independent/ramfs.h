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
int ramfs_replace(unsigned node,const uint8_t *buf,unsigned len);
int ramfs_list(unsigned node,unsigned cursor,struct vfs_dirent *out,unsigned *next);
int ramfs_remove(unsigned node);
int ramfs_clean(void);
/* Stable little-endian x86 snapshot records; no kernel pointers or references. */
struct disk_node {uint32_t type,parent,size;char name[32];uint8_t data[RAMFS_FILE_MAX];};
#define RAMFS_SNAPSHOT_SIZE (sizeof(struct disk_node)*RAMFS_NODES)
int ramfs_export(struct disk_node *out);
int ramfs_snapshot_valid(const struct disk_node *in);
int ramfs_import(const struct disk_node *in);
#endif

#ifndef GHOST_FAT32_H
#define GHOST_FAT32_H
#include <stdint.h>
#include "vfs.h"
int fat_mount(void);
void fat_unmount(void);
int fat_mounted(void);
int fat_list(const char *path,unsigned *cursor,struct vfs_dirent *entry);
int fat_read(const char *path,uint8_t *out,unsigned cap);
#endif

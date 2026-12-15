#include "diskfs.h"
#include "block.h"
#include "storage.h"
#include "ramfs.h"
#include "mp_sched.h"
#include <stddef.h>
#define SLOT_SECTORS 520u
#define IO_BATCH 32u
#define PAYLOAD (SLOT_SECTORS*BLOCK_SIZE)
#define MIN_SECTORS (1u+2u*(SLOT_SECTORS+1u))
_Static_assert(RAMFS_SNAPSHOT_SIZE<=PAYLOAD,"snapshot capacity");
static const uint8_t volume_magic[16]="GHOSTFS1-VOLUME";
static const uint8_t slot_magic[16]="GHOSTFS1-COMMIT";
static uint8_t payload[PAYLOAD] __attribute__((aligned(4096)));
static uint8_t best[PAYLOAD] __attribute__((aligned(4096)));
static uint8_t header[BLOCK_SIZE];
static unsigned mounted,active_slot,backend,write_failed;
static uint64_t volume_start,volume_sectors;
static uint64_t generation;
static uint64_t get64(const uint8_t *p){
    uint64_t v=0;for(unsigned i=0;i<8;i++)v|=(uint64_t)p[i]<<(i*8);return v;
}
static void put64(uint8_t *p,uint64_t v){for(unsigned i=0;i<8;i++)p[i]=(uint8_t)(v>>(i*8));}
static int matches(const uint8_t *a,const uint8_t *b,unsigned n){
    for(unsigned i=0;i<n;i++)if(a[i]!=b[i])return 0;
    return 1;
}
static int zero(const uint8_t *a,unsigned n){for(unsigned i=0;i<n;i++)if(a[i])return 0;return 1;}
static uint64_t base(unsigned slot){return 1u+slot*(SLOT_SECTORS+1u);}
/* All writes are relative to a selected volume, never arbitrary LBAs. */
static int range_ok(uint64_t lba,unsigned n){
    return n&&lba<volume_sectors&&n<=volume_sectors-lba;
}
static int read_many(uint64_t lba,unsigned n,uint8_t *out){
    if(!range_ok(lba,n))return 0;
    if(backend==ST_VIRTIO)return block_read_many(volume_start+lba,n,out);
    for(unsigned i=0;i<n;i+=8){
        unsigned count=n-i<8?n-i:8;
        if(!nvme_read_many(volume_start+lba+i,count,out+i*BLOCK_SIZE))return 0;
    }
    return 1;
}
static int write_many(uint64_t lba,unsigned n,const uint8_t *in){
    if(!range_ok(lba,n))return 0;
    if(backend==ST_VIRTIO)return block_write_many(volume_start+lba,n,in);
    for(unsigned i=0;i<n;i+=8){
        unsigned count=n-i<8?n-i:8;
        if(!nvme_write_many(volume_start+lba+i,count,in+i*BLOCK_SIZE))return 0;
    }
    return 1;
}
static int flush(void){return backend==ST_VIRTIO?block_flush():nvme_flush();}
int diskfs_writable(void){return mounted&&!write_failed&&(backend==ST_VIRTIO?block_writable():nvme_writable());}
const char *diskfs_backend(void){return !mounted?"none":backend==ST_VIRTIO?"virtio":"nvme-gpt";}
static int read_payload(unsigned slot){
    for(unsigned i=0;i<SLOT_SECTORS;i+=IO_BATCH){
        unsigned count=SLOT_SECTORS-i<IO_BATCH?SLOT_SECTORS-i:IO_BATCH;
        if(!read_many(base(slot)+1+i,count,payload+i*BLOCK_SIZE))return 0;
    }
    return 1;
}
unsigned diskfs_state(void){return mounted;}
uint64_t diskfs_generation(void){return generation;}
static int mount_volume(void){
    if(volume_sectors<MIN_SECTORS||!read_many(0,1,header)||
       !matches(header,volume_magic,16)||!zero(header+16,BLOCK_SIZE-16))return 0;
    unsigned dirty=0;
    for(unsigned s=0;s<2;s++){
        if(!read_many(base(s),1,header))return 0;
        if(zero(header,BLOCK_SIZE))continue;
        dirty=1;
        if(!matches(header,slot_magic,16)||!zero(header+32,BLOCK_SIZE-32))continue;
        uint64_t g=get64(header+16),crc=get64(header+24);
        if(!g||crc>UINT32_MAX)continue;
        if(!read_payload(s))return 0;
        if(storage_crc(payload,PAYLOAD)!=(uint32_t)crc||
           !zero(payload+RAMFS_SNAPSHOT_SIZE,PAYLOAD-RAMFS_SNAPSHOT_SIZE)||
           !ramfs_snapshot_valid((const struct disk_node *)payload))continue;
        if(g==generation)return 0; /* ambiguous equal generations */
        if(g>generation){
            generation=g;active_slot=s;
            for(unsigned i=0;i<PAYLOAD;i++)best[i]=payload[i];
        }
    }
    if(!generation){if(dirty)return 0;mounted=1;return 1;}
    if(!ramfs_import((const struct disk_node *)best))return 0;
    mounted=2;return 2;
}
int diskfs_mount(unsigned id,const uint8_t *root_id){
    if(mounted||!ramfs_clean())return 0;
    generation=0;active_slot=0;write_failed=0;
    backend=id;volume_start=0;volume_sectors=0;
    if(id==ST_VIRTIO)volume_sectors=storage_capacity(id);
    else if(id!=ST_NVME||!storage_ghost_partition(id,root_id,&volume_start,&volume_sectors))return 0;
    int result=mount_volume();
    if(!result){generation=0;active_slot=0;volume_sectors=0;}
    return result;
}
int diskfs_sync(void){
    if(!mp_idle()||!diskfs_writable()||generation==UINT64_MAX)return 0;
    for(unsigned i=0;i<PAYLOAD;i++)payload[i]=0;
    if(!ramfs_export((struct disk_node *)payload))return 0;
    unsigned slot=generation?active_slot^1u:0;
    /* Invalidate target header, persist payload, then publish commit. */
    for(unsigned i=0;i<BLOCK_SIZE;i++)header[i]=0;
    if(!write_many(base(slot),1,header)||!flush())goto failed;
    for(unsigned i=0;i<SLOT_SECTORS;i+=IO_BATCH){
        unsigned count=SLOT_SECTORS-i<IO_BATCH?SLOT_SECTORS-i:IO_BATCH;
        if(!write_many(base(slot)+1+i,count,payload+i*BLOCK_SIZE))goto failed;
    }
    if(!flush())goto failed;
    for(unsigned i=0;i<16;i++)header[i]=slot_magic[i];
    put64(header+16,generation+1);put64(header+24,storage_crc(payload,PAYLOAD));
    if(!write_many(base(slot),1,header)||!flush())goto failed;
    generation++;active_slot=slot;mounted=2;return 1;
failed:
    /* On uncertain persistence, require reboot and revalidation. */
    write_failed=1;return 0;
}

#include "diskfs.h"
#include "block.h"
#include "storage.h"
#include "ramfs.h"
#include "mp_sched.h"
#include <stddef.h>
#define SLOT_SECTORS 520u
#define PAYLOAD (SLOT_SECTORS*BLOCK_SIZE)
#define MIN_SECTORS (1u+2u*(SLOT_SECTORS+1u))
_Static_assert(RAMFS_SNAPSHOT_SIZE<=PAYLOAD,"snapshot capacity");
static const uint8_t volume_magic[16]="GHOSTFS1-VOLUME";
static const uint8_t slot_magic[16]="GHOSTFS1-COMMIT";
static uint8_t payload[PAYLOAD] __attribute__((aligned(4096)));
static uint8_t best[PAYLOAD] __attribute__((aligned(4096)));
static uint8_t header[BLOCK_SIZE];
static unsigned mounted,active_slot;
static uint64_t generation;
static uint32_t crc32(const uint8_t *p,unsigned n){
    uint32_t crc=~0u;
    for(unsigned i=0;i<n;i++){
        crc^=p[i];
        for(unsigned b=0;b<8;b++)crc=(crc>>1)^((crc&1)?0xedb88320u:0);
    }
    return ~crc;
}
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
static int read_payload(unsigned slot){
    for(unsigned i=0;i<SLOT_SECTORS;i++)
        if(!storage_read(ST_VIRTIO,base(slot)+1+i,payload+i*BLOCK_SIZE))return 0;
    return 1;
}
unsigned diskfs_state(void){return mounted;}
uint64_t diskfs_generation(void){return generation;}
int diskfs_mount(void){
    if(mounted||!ramfs_clean())return 0;
    if(storage_capacity(ST_VIRTIO)<MIN_SECTORS||!storage_read(ST_VIRTIO,0,header)||
       !matches(header,volume_magic,16)||!zero(header+16,BLOCK_SIZE-16))return 0;
    unsigned dirty=0;
    for(unsigned s=0;s<2;s++){
        if(!storage_read(ST_VIRTIO,base(s),header))return 0;
        if(zero(header,BLOCK_SIZE))continue;
        dirty=1;
        if(!matches(header,slot_magic,16)||!zero(header+32,BLOCK_SIZE-32))continue;
        uint64_t g=get64(header+16),crc=get64(header+24);
        if(!g||crc>UINT32_MAX)continue;
        if(!read_payload(s))return 0;
        if(crc32(payload,PAYLOAD)!=(uint32_t)crc||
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
int diskfs_sync(void){
    if(!mp_idle()||!mounted||!block_writable()||generation==UINT64_MAX)return 0;
    for(unsigned i=0;i<PAYLOAD;i++)payload[i]=0;
    if(!ramfs_export((struct disk_node *)payload))return 0;
    unsigned slot=generation?active_slot^1u:0;
    /* Invalidate target header, persist payload, then publish commit. */
    for(unsigned i=0;i<BLOCK_SIZE;i++)header[i]=0;
    if(!block_write(base(slot),header)||!block_flush())return 0;
    for(unsigned i=0;i<SLOT_SECTORS;i++)
        if(!block_write(base(slot)+1+i,payload+i*BLOCK_SIZE))return 0;
    if(!block_flush())return 0;
    for(unsigned i=0;i<16;i++)header[i]=slot_magic[i];
    put64(header+16,generation+1);put64(header+24,crc32(payload,PAYLOAD));
    if(!block_write(base(slot),header)||!block_flush())return 0;
    generation++;active_slot=slot;mounted=2;return 1;
}

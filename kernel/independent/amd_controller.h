#ifndef GHOST_AMD_CONTROLLER_H
#define GHOST_AMD_CONTROLLER_H
#include <stdint.h>
#include <stddef.h>
#include "spin_guard.h"
/* Each controller owns its table, queues, fence word, cursors and identity.
 * The qualified backend currently instantiates exactly one of these objects.
 * Do not infer multi-unit activation from this layout. */
enum { AMD_REQUESTERS = 1u << 16 };
typedef uint64_t amd_table[AMD_REQUESTERS][4];
struct amd_controller {
    uint64_t (*dte)[4];
    _Alignas(4096) uint64_t cmd[256][2];
    _Alignas(4096) volatile uint64_t evt[256][2];
    _Alignas(4096) volatile uint64_t completion;
    struct spin_guard command_guard;
    uintptr_t regs;
    uint64_t base,cookie;
    unsigned unit,cap,tail,head,commands,events,bad;
};
_Static_assert(sizeof(amd_table)==2097152,"full DTE table size");
_Static_assert(sizeof(((struct amd_controller *)0)->cmd)==4096,"command ring size");
_Static_assert(sizeof(((struct amd_controller *)0)->evt)==4096,"event ring size");

_Static_assert(offsetof(struct amd_controller,cmd)%4096==0,"command alignment");
_Static_assert(offsetof(struct amd_controller,evt)%4096==0,"event alignment");
_Static_assert(offsetof(struct amd_controller,completion)%4096==0,"completion alignment");
enum { AMD_DTE_SIZE_FIELD = sizeof(amd_table)/4096 - 1 };
_Static_assert(AMD_DTE_SIZE_FIELD==511,"device table page encoding");
/* Only for a stopped controller, before publishing any attachments. */
static inline void amd_init_table(struct amd_controller *ctl){
    for(unsigned i=0;i<AMD_REQUESTERS;i++){
        ctl->dte[i][0]=1;
        for(unsigned j=1;j<4;j++)ctl->dte[i][j]=0;
    }
}
#endif

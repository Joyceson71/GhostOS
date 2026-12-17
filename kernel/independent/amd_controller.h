#ifndef GHOST_AMD_CONTROLLER_H
#define GHOST_AMD_CONTROLLER_H
#include <stdint.h>
#include <stddef.h>
/* Each controller owns its table, queues, fence word, cursors and identity.
 * The qualified backend currently instantiates exactly one of these objects.
 * Do not infer multi-unit activation from this layout. */
struct amd_controller {
    _Alignas(4096) uint64_t dte[256][4];
    _Alignas(4096) uint64_t cmd[256][2];
    _Alignas(4096) volatile uint64_t evt[256][2];
    _Alignas(4096) volatile uint64_t completion;
    uintptr_t regs;
    uint64_t base,cookie;
    unsigned unit,cap,tail,head,commands,events,bad;
};
_Static_assert(sizeof(((struct amd_controller *)0)->dte)==8192,"lab DTE table size");
_Static_assert(sizeof(((struct amd_controller *)0)->cmd)==4096,"command ring size");
_Static_assert(sizeof(((struct amd_controller *)0)->evt)==4096,"event ring size");
_Static_assert(offsetof(struct amd_controller,dte)%4096==0,"device table alignment");
_Static_assert(offsetof(struct amd_controller,cmd)%4096==0,"command alignment");
_Static_assert(offsetof(struct amd_controller,evt)%4096==0,"event alignment");
_Static_assert(offsetof(struct amd_controller,completion)%4096==0,"completion alignment");
#endif

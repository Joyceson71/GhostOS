#ifndef GHOST_START_H
#define GHOST_START_H
#include <stdint.h>
#define GHOST_ARG_MAX 6u
#define GHOST_ENV_MAX 6u
#define GHOST_STR_MAX 64u
struct ghost_startup {
    uint64_t argument;
    uint32_t argc,envc;
    char argv[GHOST_ARG_MAX][GHOST_STR_MAX];
    char env[GHOST_ENV_MAX][GHOST_STR_MAX];
};
_Static_assert(sizeof(struct ghost_startup)==784,"startup ABI");
#endif

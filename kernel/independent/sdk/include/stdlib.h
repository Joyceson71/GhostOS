#ifndef GHOST_STDLIB_H
#define GHOST_STDLIB_H
#include <stddef.h>
#define EXIT_SUCCESS 0
#define EXIT_FAILURE 1
void *malloc(size_t);
void free(void *);
void *calloc(size_t,size_t);
void *realloc(void *,size_t);
int atoi(const char *);
char *getenv(const char *);
int setenv(const char *,const char *,int);
int unsetenv(const char *);
extern char **environ;
_Noreturn void exit(int);
_Noreturn void abort(void);
#endif

#ifndef GHOST_STDIO_H
#define GHOST_STDIO_H
#include <stddef.h>
#define EOF (-1)
#define SEEK_SET 0
typedef struct ghost_file FILE;
extern FILE *stdout,*stderr;
FILE *fopen(const char *,const char *);
int fclose(FILE *);
int fflush(FILE *);
size_t fread(void *,size_t,size_t,FILE *);
size_t fwrite(const void *,size_t,size_t,FILE *);
int fseek(FILE *,long,int);
int ferror(FILE *);
int feof(FILE *);
int fputc(int,FILE *);
int fputs(const char *,FILE *);
int puts(const char *);
int putchar(int);
int printf(const char *,...);
int fprintf(FILE *,const char *,...);
#endif

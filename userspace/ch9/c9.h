#ifndef NULLOS_C9
#define NULLOS_C9
#include <stddef.h>
#include <stdint.h>
#include "../compat/linux.h"
typedef long ssize_t;
size_t strlen(const char *);
void *memcpy(void *,const void *,size_t);
void *memset(void *,int,size_t);
int memcmp(const void *,const void *,size_t);
int strcmp(const char *,const char *);
void *malloc(size_t);
void *calloc(size_t,size_t);
void free(void *);
ssize_t write(int,const void *,size_t);
ssize_t read(int,void *,size_t);
long lseek(int,long,int);
int close(int);
int open(const char *,int);
int pipe(int *);
int fork(void);
int waitpid(int,int *,int);
int dup(int);
int puts(const char *);
int write_all(int,const void *,size_t);
#endif

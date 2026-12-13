#ifndef NULLOS_C89_H
#define NULLOS_C89_H
#include <stddef.h>
#include <stdint.h>

#define O_RDONLY 0
#define STDOUT_FILENO 1
#define STDERR_FILENO 2
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2
#define EBADF 9
#define ENOENT 2
#define EINVAL 22
#define EROFS 30
#define EMFILE 24
#define ENOMEM 12
typedef long ssize_t;
typedef long off_t;
typedef int pid_t;
int *null_errno(void);
#define errno (*null_errno())
size_t strlen(const char *);
int strcmp(const char *,const char *);
void *memcpy(void *,const void *,size_t);
void *memmove(void *,const void *,size_t);
void *memset(void *,int,size_t);
int memcmp(const void *,const void *,size_t);
void *malloc(size_t);
void *calloc(size_t,size_t);
void *realloc(void *,size_t);
void free(void *);
int puts(const char *);
int putchar(int);
/* Supported conversions: %% %s %c %d %u %x. */
int printf(const char *,...);
int open(const char *,int);
int close(int);
off_t lseek(int,off_t,int);
ssize_t read(int,void *,size_t);
ssize_t write(int,const void *,size_t);
pid_t getpid(void);
int isatty(int);
int sched_yield(void);
_Noreturn void _exit(int);
#endif

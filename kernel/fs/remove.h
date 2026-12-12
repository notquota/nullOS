#ifndef NULLOS_REMOVE_H
#define NULLOS_REMOVE_H

#include <stdbool.h>

/*
 * Remove a file and release its allocated blocks.
 */
bool nullfs_unlink(const char *path);

/*
 * Remove an empty directory.
 */
bool nullfs_rmdir(const char *path);

#endif
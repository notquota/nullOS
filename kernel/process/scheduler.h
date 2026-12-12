#ifndef NULLOS_SCHEDULER_H
#define NULLOS_SCHEDULER_H

#include "thread.h"

bool scheduler_init(void);

bool scheduler_step(void);

size_t scheduler_run(size_t budget);

bool scheduler_self_test(void);

#endif
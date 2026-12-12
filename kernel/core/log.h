#ifndef NULLOS_LOG_H
#define NULLOS_LOG_H

#include "../drivers/vga.h"

enum log_level {
    LOG_INFO,
    LOG_WARN,
    LOG_ERROR
};

void kernel_log(
    struct vga_console *console,
    enum log_level level,
    const char *message
);

_Noreturn void console_panic(
    struct vga_console *console,
    const char *reason
);

#endif
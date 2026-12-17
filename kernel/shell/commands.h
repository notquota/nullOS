#ifndef NULLOS_COMMANDS_H
#define NULLOS_COMMANDS_H

#include "../drivers/vga.h"
#include "../security/account.h"
#include "../core/config.h"
#include "../fs/directory.h"

#define SHELL_PATH_CAPACITY \
    (NULLFS_PATH_DEPTH * (NULLFS_NAME_MAX + 1u) + 1u)

#define SHELL_LINE_CAPACITY 256u

typedef bool (*shell_input_fn)(
    struct vga_console *,
    char *,
    unsigned,
    bool
);

struct shell_session {
    char name[ACCOUNT_NAME_MAX + 1];
    unsigned uid, gid;
    const char *group;
    const char *home;
    bool authenticated;
    bool must_change;
    char home_text[ACCOUNT_NAME_MAX+8];
    char group_text[ACCOUNT_NAME_MAX+1];
};

#define AUTH_PATH "/var/log/auth.log"
#define LOGIN_IDLE_TICKS (15ull*60ull*100ull)
bool login_check(struct shell_session *, const char *, const char *);
bool auth_event(const char *,unsigned,unsigned);
bool switch_session(struct vga_console *,struct shell_session *,char *,const char *,shell_input_fn);

void packages143_login(struct vga_console *);
void ast_login10(struct vga_console *);
bool commands_execute(
    struct vga_console *console,
    char cwd[SHELL_PATH_CAPACITY],
    char *line,
    const struct shell_session *session,
    struct system_config *cfg,
    shell_input_fn input
);

#endif
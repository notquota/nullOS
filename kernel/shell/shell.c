#include "shell.h"
#include "../drivers/ata.h"
#include "../drivers/https12.h"
#include "commands.h"
#include "../security/identity.h"
#include "memory.h"
#include "../drivers/keys.h"

#include "../mm/heap.h"
#include "../drivers/legacy.h"
#include "../drivers/keys.h"
#include "../security/account.h"
#include "../security/crypto.h"
#include "../core/config.h"

static void print_line(
    struct vga_console *console,
    const char *text
)
{
    vga_write(console, text);
    vga_putc(console, '\n');
}

static bool timing __attribute__((section(".data")))=false;
static bool expired __attribute__((section(".data")))=false;
static uint64_t activity __attribute__((section(".data")))=0;

static bool idle_at(uint64_t now)
{
    return timing && (expired || now-activity>=LOGIN_IDLE_TICKS);
}

#include "../drivers/ipv4.h"
static char read_key(void)
{
    char c;

    for (;;) {
        net_poll();
        __asm__ volatile ("cli" ::: "memory");

        if (idle_at(timer_ticks())) {
            expired=true;
            __asm__ volatile ("sti" ::: "memory");
            return 0;
        }
        if (keyboard_pop(&c)) {
            activity=timer_ticks();
            __asm__ volatile ("sti" ::: "memory");
            return c;
        }

        __asm__ volatile ("sti; hlt" ::: "memory");
    }
}

static void copy_string(char *out, const char *in)
{
    while ((*out++ = *in++)) {
    }
}

static bool read_line(
    struct vga_console *console,
    char *buffer,
    unsigned capacity,
    bool hidden
)
{
    unsigned length = 0;
    bool overflow = false;

    crypto_wipe(buffer, capacity);

    for (;;) {
        char c = read_key();
        if(hidden && !expired) account_key_timing();
        if (expired) {
            crypto_wipe(buffer,capacity);
            return false;
        }

        /* Keyboard page scrolling. */

        if (c == KEY_PAGE_UP) {
            vga_scroll(console, 24);
            continue;
        }

        if (c == KEY_PAGE_DOWN) {
            vga_scroll(console, -24);
            continue;
        }

        /* Mouse and trackpad scrolling. */

        if (c == KEY_SCROLL_UP) {
            vga_scroll(console, 3);
            continue;
        }

        if (c == KEY_SCROLL_DOWN) {
            vga_scroll(console, -3);
            continue;
        }

        /* Return to live terminal on typing. */

        vga_live(console);

        if (c == '\n') {
            vga_putc(console, '\n');

            return !overflow;
        }

        if (c == '\b') {
            if (length) {
                buffer[--length] = 0;

                if (!hidden)
                    vga_backspace(console);
            }

            continue;
        }

        if (c >= 32 && c <= 126) {
            if (length + 1 >= capacity) {
                overflow = true;
            } else {
                buffer[length++] = c;

                if (!hidden)
                    vga_putc(console, c);
            }
        }
    }
}

static void status_ok(
    struct vga_console *console,
    const char *message
)
{
    vga_write(console, "[  ");

    vga_set_color(
        console,
        VGA_LIGHT_GREEN,
        VGA_BLACK
    );

    vga_write(console, "OK");

    vga_set_color(
        console,
        VGA_LIGHT_GREY,
        VGA_BLACK
    );

    vga_write(console, "  ] ");

    print_line(console, message);
}

/* Profile chooser backed by the existing identity database. */

/* Create a normal user profile using the identity database. */
static bool register_profile(
    struct vga_console *console,
    char *result, char *pending
)
{
    char name[ACCOUNT_NAME_MAX + 1] = {0};
    char password[ACCOUNT_PASSWORD_MAX+1] = {0};
    char confirmation[ACCOUNT_PASSWORD_MAX+1] = {0};

    bool success = false;

    print_line(console, "Register a new profile.");

    vga_write(console, "New username: ");

    if (!read_line(console, name, sizeof(name), false) ||
        !account_valid_name(name)) {
        print_line(console, "Start with a lowercase letter. Use a-z, 0-9, _ or - (max 32).");
        goto done;
    }

    if (identity_find(false, name)) {
        print_line(console, "That username already exists.");
        goto done;
    }

    vga_write(console, "New password: ");

    if (!read_line(console, password, sizeof(password), true) ||
        !password[0]) {
        print_line(console, "Use 1 to 64 printable characters.");
        goto done;
    }

    vga_write(console, "Confirm password: ");

    if (!read_line(console, confirmation,
                   sizeof(confirmation), true)) {
        print_line(console, "Password confirmation failed.");
        goto done;
    }

    bool matches = true;

    for (unsigned i = 0; ; ++i) {
        if (password[i] != confirmation[i]) {
            matches = false;
            break;
        }

        if (!password[i])
            break;
    }

    if (!matches) {
        print_line(console, "Passwords do not match.");
        goto done;
    }

    print_line(console,"Saving profile. Please wait...");
    enum identity_result status=identity_register(name,password);
    if(status!=ID_OK){
        print_line(console,status==ID_HOME?"Home exists or cannot be created. Try another name.":
            status==ID_FULL?"Profile limit reached.":
            status==ID_INVALID?"Reserved name or invalid password.":
            status==ID_ENTROPY?"Insufficient input timing. Retry password entry.":
            "Cannot save profile. Check NullFS space and permissions.");
        goto done;
    }
    copy_string(pending,password);
    copy_string(result, name);
    print_line(console, "Profile registered successfully.");
    success = true;

done:
    crypto_wipe(password, sizeof(password));
    crypto_wipe(confirmation, sizeof(confirmation));
    crypto_wipe(name, sizeof(name));

    return success;
}

static bool choose_profile(struct vga_console *console, char *name, char *pending)
{
    pending[0]=0;
    char choice[ACCOUNT_NAME_MAX + 1] = {0};
    if (identity_load() != ID_OK) {
        print_line(console, "Profile database unavailable. Administrator login only.");
        return account_root_name(name);
    }
    unsigned count = identity_count(false);
    if (!count) {
        print_line(console, "No profiles registered.");
        return false;
    }
    print_line(console, "============== NULL OS ==============");
    print_line(console, "Select a profile:");
    for (unsigned i=0; i<count; ++i) {
        const struct identity_record *u=identity_at(false,i);
        if (!u) continue;
        char digits[12]; unsigned v=i+1,k=0;
        do { digits[k++]=(char)('0'+v%10); v/=10; } while(v && k<10);
        while(k) vga_putc(console,digits[--k]);
        vga_write(console,". "); vga_write(console,u->name);
        print_line(console,u->locked?" [locked]":"");
    }
    print_line(console,"R. Register a new profile");
    vga_write(console,"Profile number or username: ");
    if (!read_line(console,choice,sizeof choice,false) || !*choice)
        return false;
    if ((choice[0] == 'R' || (choice[0] == 'r' && !identity_find(false,choice))) &&
        choice[1] == 0) {
        return register_profile(console, name, pending);
    }


    unsigned selected=0; bool numeric=true;
    for(unsigned i=0;choice[i];++i) {
        if(choice[i]<'0'||choice[i]>'9') { numeric=false; break; }
        selected=selected*10u+(unsigned)(choice[i]-'0');
        if(selected>count) { numeric=false; break; }
    }
    if(numeric && selected) {
        const struct identity_record *u=identity_at(false,selected-1);
        if(!u) return false;
        copy_string(name,u->name); return true;
    }
    const struct identity_record *u=identity_find(false,choice);
    if(!u) { print_line(console,"Unknown profile."); return false; }
    copy_string(name,u->name); return true;
}

static void unlocked_session(
    struct vga_console *console,
    struct shell_session *session
)
{
    char *name=session->name;
    char password[ACCOUNT_PASSWORD_MAX + 1];
    char confirm[ACCOUNT_PASSWORD_MAX + 1];

    for (;;) {
        enum account_state state = account_status();

        if (state == ACCOUNT_INVALID) {
            print_line(
                console,
                "Invalid account record. Access refused."
            );

            for (;;)
                __asm__ volatile ("hlt");
        }

        if (state == ACCOUNT_PENDING) {
            print_line(console, "System configuration required.");
            print_line(console, "Current identity: nullos");

            vga_write(console, "Root Username [root]: ");

            if (!read_line(
                console,
                name,
                ACCOUNT_NAME_MAX + 1,
                false
            )) {
                print_line(console, "Username too long.");
                continue;
            }

            if (!*name)
                copy_string(name, "root");

            if (!account_valid_name(name)) {
                print_line(console, "Invalid or reserved username.");
                continue;
            }

            print_line(
                console,
                "Choose a password (1-64 characters). Typing is hidden."
            );

            vga_write(console, "Root Password: ");

            bool first = read_line(
                console,
                password,
                sizeof(password),
                true
            );

            vga_write(console, "Confirm Password: ");

            bool second = read_line(
                console,
                confirm,
                sizeof(confirm),
                true
            );

            bool match =
                first && *password &&
                second &&
                crypto_equal(
                    (uint8_t *)password,
                    (uint8_t *)confirm,
                    sizeof(password)
                );

            enum account_result result =
                ACCOUNT_BAD_PASSWORD;

            if (match) {
                print_line(console,"Saving administrator account. Please wait...");
                result = account_create_root(name, password);
            }

            crypto_wipe(password, sizeof(password));
            crypto_wipe(confirm, sizeof(confirm));

            if (!match) {
                print_line(
                    console,
                    "Passwords are empty, too long, or different."
                );

                continue;
            }

            if (result == ACCOUNT_OK) {
                session->uid=session->gid=0;
                session->authenticated=true;
                session->group="root";
                session->home="/root";
                status_ok(console, "Root account configured.");
                status_ok(console, "Session initialized.");
                return;
            }

            if (result == ACCOUNT_NO_ENTROPY) {
                print_line(
                    console,
                    "Hardware randomness unavailable."
                );
            } else {
                print_line(console, "Account creation failed.");
            }

        } else {
            if (!choose_profile(console, name, password)) {
                print_line(console,
                    "Choose a valid profile to continue.");
                continue;
            }

            bool valid=true;
            if(!*password){
                vga_write(console,"Password: ");
                valid=read_line(console,password,sizeof password,true);
            }
            print_line(console,"Checking credentials. Please wait...");
            struct shell_session candidate={0};
            bool ok=valid && login_check(&candidate,name,password);
            crypto_wipe(password,sizeof password);
            if(ok) {
                *session=candidate;
                session->home=session->home_text;
                session->group=session->group_text;
                return;
            }
            (void)auth_event("login-failed",~0u,~0u);
            print_line(console,"Authentication failed.");
        }
    }
}

static bool command_is(
    const char *line,
    const char *command
)
{
    while (*line == ' ')
        ++line;

    while (*command) {
        if (*command == ' ') {
            if (*line != ' ')
                return false;

            while (*line == ' ')
                ++line;

            ++command;

        } else {
            if (*line != *command)
                return false;

            ++line;
            ++command;
        }
    }

    while (*line == ' ')
        ++line;

    return *line == 0;
}

static bool update_account(
    struct vga_console *console,
    char name[ACCOUNT_NAME_MAX + 1],
    bool rename
)
{
    char current[ACCOUNT_PASSWORD_MAX + 1] = {0};
    char next[ACCOUNT_PASSWORD_MAX + 1] = {0};
    char confirm[ACCOUNT_PASSWORD_MAX + 1] = {0};

    char new_name[ACCOUNT_NAME_MAX + 1] = {0};

    bool active = true;

    copy_string(new_name, name);

    if (rename) {
        vga_write(console, "New Root Username: ");

        if (
            !read_line(
                console,
                new_name,
                sizeof(new_name),
                false
            ) ||
            !account_valid_name(new_name) || !identity_root_rename_ok(new_name)
        ) {
            print_line(console, "Invalid or reserved username.");
            goto done;
        }
    }

    vga_write(console, "Current Password: ");

    if (!read_line(
        console,
        current,
        sizeof(current),
        true
    )) {
        print_line(console, "Password too long.");
        goto done;
    }

    if (rename) {
        copy_string(next, current);

    } else {
        print_line(
            console,
            "Choose a password (1-64 characters). Typing is hidden."
        );

        vga_write(console, "New Password: ");

        bool first = read_line(
            console,
            next,
            sizeof(next),
            true
        );

        vga_write(console, "Confirm Password: ");

        bool second = read_line(
            console,
            confirm,
            sizeof(confirm),
            true
        );

        if (
            !first || !*next ||
            !second ||
            !crypto_equal(
                (uint8_t *)next,
                (uint8_t *)confirm,
                sizeof(next)
            )
        ) {
            print_line(
                console,
                "Passwords are empty, too long, or different."
            );

            goto done;
        }
    }

    enum account_result result =
        account_update_root(
            name,
            current,
            new_name,
            next
        );

    if (result == ACCOUNT_OK) {
        copy_string(name, new_name);

        status_ok(
            console,
            rename
                ? "Root username updated."
                : "Root password updated."
        );

    } else if (result == ACCOUNT_AUTH_FAILED) {
        print_line(
            console,
            "Current password incorrect or account unavailable."
        );

    } else if (result == ACCOUNT_NO_ENTROPY) {
        print_line(
            console,
            "Hardware randomness unavailable. No changes made."
        );

    } else if (result == ACCOUNT_STORAGE_ERROR) {
        print_line(
            console,
            "Account write could not be verified. Logging out."
        );

        active = false;

    } else {
        print_line(console, "Invalid account settings.");
    }

done:

    crypto_wipe(current, sizeof(current));
    crypto_wipe(next, sizeof(next));
    crypto_wipe(confirm, sizeof(confirm));
    crypto_wipe(new_name, sizeof(new_name));

    return active;
}

_Noreturn void shell_run(struct vga_console *console)
{
    struct shell_session session = {0};
    char *name = session.name;
    char cwd[SHELL_PATH_CAPACITY];
    char line[SHELL_LINE_CAPACITY];

    struct system_config cfg;

    /*
     * Verify the kernel heap before starting
     * account configuration or authentication.
     */

    if (heap_self_test()) {
        status_ok(console, "Kernel heap initialized.");
        char boot_seed[65]={0};
        int seeded=ata_boot_seed23(boot_seed);
        if(seeded==1 && https_seed22(boot_seed))
            status_ok(console,"HTTPS seeded automatically for this boot.");
        else if(seeded)
            print_line(console,"Disk seed unavailable. Check disk writes or re-personalize.");
        crypto_wipe(boot_seed,sizeof boot_seed);
        net_start();

        net_poll();

        if (net4.up)
            status_ok(
                console,
                "Initialized eth0. DHCP pending."
            );
        else
            print_line(console, net4.state);


    } else {
        print_line(console, "Kernel heap self-test failed.");

        for (;;)
            __asm__ volatile ("cli; hlt");
    }

    for (;;) {
        /* This login routine only returns after root setup or authentication. */
        expired=false;
        timing=false;
        unlocked_session(console,&session);
        if (!auth_event("login",session.uid,session.uid))
            print_line(console,"Warning: authentication log unavailable.");
        if(session.must_change)
            print_line(console,"Legacy blank password: run passwd before continuing.");
        timing=true;
        activity=timer_ticks();

        if (!config_init(&cfg)) {
            copy_string(cfg.hostname, "nullos");

            cfg.clock_24h = true;

            print_line(
                console,
                "Configuration unavailable; using defaults."
            );
        }

        copy_string(cwd, session.home);
        if(!session.uid && !session.must_change){
            packages143_login(console);
            ast_login10(console);
            activity=timer_ticks();
        }

        for (;;) {
            vga_set_color(
                console,
                VGA_LIGHT_CYAN,
                VGA_BLACK
            );

            vga_write(console, name);
            vga_putc(console, '@');

            vga_write(console, cfg.hostname);
            vga_putc(console, ':');

            vga_write(console, cwd);
            vga_write(console, session.uid == 0 ? "# " : "$ ");

            vga_set_color(
                console,
                VGA_LIGHT_GREY,
                VGA_BLACK
            );

            if (!read_line(
                console,
                line,
                sizeof(line),
                false
            )) {
                if (expired) break;
                print_line(console, "Command too long.");
                continue;
            }

            bool active;

            char *verb=line;
            while(*verb==' ' || *verb=='\t') ++verb;
            if(session.must_change && !command_is(line,"passwd") && !command_is(line,"logout")) {
                print_line(console,"Set a nonblank root password with passwd, or logout.");
                active=true;
            } else if (verb[0]=='s' && verb[1]=='u' &&
                       (!verb[2] || verb[2]==' ' || verb[2]=='\t')) {
                char *target=verb+2;
                while(*target==' ' || *target=='\t') ++target;
                (void)switch_session(console,&session,cwd,target,read_line);
                active=true;
            } else if (session.uid!=0) {
                active=commands_execute(console,cwd,line,&session,&cfg,read_line);
            } else if (command_is(line, "passwd")) {
                active = update_account(
                    console,
                    name,
                    false
                );

            } else if (
                command_is(line, "account rename")
            ) {
                active = update_account(
                    console,
                    name,
                    true
                );

            } else if (memory_command(console, line)) {
                active = true;

            } else {
                active = commands_execute(
                    console,
                    cwd,
                    line,
                    &session,
                    &cfg,
                    read_line
                );

            }

            crypto_wipe(line, sizeof(line));

            if (session.must_change && active && !expired &&
                !account_authenticate_root(session.name,"")) {
                /* End the restricted session, never promote it on a failed credential read. */
                active=false;
            }
            if (!active || expired)
                break;
        }

        timing=false;
        bool logged=auth_event(expired?"expired":"logout",session.uid,session.uid);
        crypto_wipe(&session, sizeof(session));
        crypto_wipe(cwd, sizeof(cwd));
        crypto_wipe(line, sizeof(line));
        vga_clear(console);
        if(expired) print_line(console,"Session expired (15 minutes idle).");
        if(!logged) print_line(console,"Warning: audit write failed.");
        expired=false;

        print_line(
            console,
            "Current identity: nullos"
        );
    }
}
/* Shares network polling and the session timeout. */
char editor_read_key(void){return read_key();}

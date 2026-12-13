/* The regular shell is a deliberately small allowlist. No fallback to root dispatch. */
static void bind_session(struct shell_session *s)
{
    s->home=s->home_text;
    s->group=s->group_text;
}

static void root_session(struct shell_session *s,const char *name)
{
    crypto_wipe(s,sizeof *s);
    copy_string(s->name,name);
    copy_string(s->home_text,"/root");
    copy_string(s->group_text,"root");
    bind_session(s);
    s->authenticated=true;
}

bool login_check(struct shell_session *out,const char *name,const char *password)
{
    char administrator[ACCOUNT_NAME_MAX+1];
    if (!account_root_name(administrator) || !account_valid_name(name)) return false;
    if (equal(name,administrator)) {
        if (!account_authenticate_root(name,password)) return false;
        root_session(out,name);
        out->must_change=!*password;
        return true;
    }
    /* A blank administrator password must be changed before enabling multiuser use. */
    if (account_authenticate_root(administrator,"") || !identity_verify(name,password))
        return false;
    const struct identity_record *u=identity_find(false,name);
    if (!u || u->id<1000 || !u->gid || !u->home[0]) return false;
    const struct identity_record *g=0;
    for (unsigned i=0;i<identity_count(true);i++) {
        const struct identity_record *p=identity_at(true,i);
        if (p->id==u->gid) {g=p;break;}
    }
    if (!g) return false;
    crypto_wipe(out,sizeof *out);
    copy_string(out->name,u->name);
    out->uid=u->id;out->gid=u->gid;
    copy_string(out->group_text,g->name);
    copy_string(out->home_text,"/home/");
    copy_string(out->home_text+6,u->home);
    bind_session(out);
    out->authenticated=true;
    return true;
}

/* Bounded append log; event labels are constants, never command input. */
static char logbuf[4000] __attribute__((section(".data")))={0};
static unsigned decimal(char *p,uint64_t x)
{
    char digits[20];
    unsigned n=0;
    do {digits[n++]=(char)('0'+x%10);x/=10;} while(x);
    for (unsigned i=0;i<n;i++) p[i]=digits[n-1-i];
    return n;
}
bool auth_event(const char *event,unsigned actor,unsigned target)
{
    struct nullfs_entry e;
    uint32_t n=0;
    if (!nullfs_lookup(AUTH_PATH,&e)) {
        if (!nullfs_create_entry(AUTH_PATH,NULLFS_FILE,0)) return false;
    } else if (e.type!=NULLFS_FILE ||
               !nullfs_read_file(AUTH_PATH,logbuf,sizeof logbuf,&n)) return false;
    if (n && logbuf[n-1]!='\n') return false;
    if (length(event)>32) return false;
    if (n>sizeof logbuf-96) {
        unsigned cut=0;
        while (cut<n && logbuf[cut++]!='\n') {}
        while (n-cut>sizeof logbuf-96) {
            while (cut<n && logbuf[cut++]!='\n') {}
        }
        for(unsigned i=cut;i<n;i++) logbuf[i-cut]=logbuf[i];
        n-=cut;
    }
    n+=decimal(logbuf+n,timer_ticks()/100);
    logbuf[n++]=' ';
    while (*event) logbuf[n++]=*event++;
    logbuf[n++]=' ';
    if (actor==~0u) logbuf[n++]='-'; else n+=decimal(logbuf+n,actor);
    logbuf[n++]=' ';
    if (target==~0u) logbuf[n++]='-'; else n+=decimal(logbuf+n,target);
    logbuf[n++]='\n';
    return nullfs_write_file(AUTH_PATH,logbuf,n);
}
static bool ask_secret(struct vga_console *c,shell_input_fn input,char *pw)
{
    vga_write(c,"Password: ");
    return input && input(c,pw,ACCOUNT_PASSWORD_MAX+1,true) && *pw;
}

bool switch_session(struct vga_console *c,struct shell_session *s,char *cwd,
                    const char *target,shell_input_fn input)
{
    struct shell_session next={0};
    char pw[ACCOUNT_PASSWORD_MAX+1]={0};
    char admin[ACCOUNT_NAME_MAX+1];
    if (!*target) {
        if (!account_root_name(admin)) return false;
        target=admin;
    }
    bool ok=s->authenticated && !s->must_change && account_valid_name(target) &&
        ask_secret(c,input,pw) && login_check(&next,target,pw) && !next.must_change;
    crypto_wipe(pw,sizeof pw);
    if (!auth_event(ok?"su-ok":"su-fail",s->uid,ok?next.uid:~0u)) {
        print_line(c,"Audit unavailable; switch denied.");return false;
    }
    if (!ok) {print_line(c,"Authentication failed.");return false;}
    *s=next;bind_session(s);
    copy_string(cwd,s->home);
    vga_clear(c);
    return true;
}

static bool allowed_bits(const struct shell_session *s,const char *p,unsigned need)
{
    unsigned mode,uid;
    if (private_file(p) || !nf_attr(p,&mode,&uid,false)) return false;
    unsigned shift=0;
    if (uid==s->uid) shift=6;
    else if (uid) {
        /* v1 NullFS stores a UID but no GID. Use the owner's current primary group. */
        const struct identity_record *me=identity_find(false,s->name);
        if (!me || me->id!=s->uid) return false;
        for(unsigned i=1;i<identity_count(false);i++) {
            const struct identity_record *owner=identity_at(false,i);
            if (owner->id==uid && identity_member(me,owner->gid)) {shift=3;break;}
        }
    }
    return ((mode>>shift)&need)==need;
}
static bool traverse(const struct shell_session *s,char *p)
{
    if (!allowed_bits(s,"/",1) || ancestor("/root",p) || private_file(p)) return false;
    for(unsigned i=1;p[i];i++) if(p[i]=='/') {
        p[i]=0;
        struct nullfs_entry e;
        bool ok=nullfs_lookup(p,&e) && e.type==NULLFS_DIRECTORY && allowed_bits(s,p,1);
        p[i]='/';
        if (!ok) return false;
    }
    return true;
}
static bool can_create(const struct shell_session *s,char *p)
{
    if(!ancestor(s->home,p) || equal(s->home,p) || protected_file(p) || reserved_dir(p))
        return false;
    unsigned i=length(p);
    while(i && p[i]!='/') --i;
    if(!i) return false;
    p[i]=0;
    unsigned uid,mode;
    bool ok=nf_attr(p,&mode,&uid,false) && uid==s->uid && allowed_bits(s,p,3);
    p[i]='/';
    return ok;
}
static void limited(struct vga_console *c,char *cwd,const struct shell_session *s,
                    char *cmd,char *arg,shell_input_fn input)
{
    if (identity_load()!=ID_OK) goto denied;
    const struct identity_record *me=identity_find(false,s->name);
    if (!me || s->uid!=me->id || me->locked || !me->has_password) goto denied;
    if (equal(cmd,"groups") && !*arg) {
        for(unsigned i=0;i<identity_count(true);i++) {
            const struct identity_record *g=identity_at(true,i);
            if(identity_member(me,g->id)) {vga_write(c,g->name);vga_putc(c,' ');}
        }
        vga_putc(c,'\n');return;
    }
    if (equal(cmd,"passwd") && !*arg) {
        char pw[ACCOUNT_PASSWORD_MAX+1]={0};
        bool ok=ask_secret(c,input,pw) && identity_verify(s->name,pw);
        crypto_wipe(pw,sizeof pw);
        if(!ok) {print_line(c,"Authentication failed.");return;}
        change_password(c,s->name,input);
        return;
    }
    if (equal(cmd,"echo")) {print_line(c,arg);return;}
    bool ls=equal(cmd,"ls"),cd=equal(cmd,"cd"),cat=equal(cmd,"cat");
    bool mkdir=equal(cmd,"mkdir"),touch=equal(cmd,"touch"),write=equal(cmd,"write");
    bool chmod=equal(cmd,"chmod"),rm=equal(cmd,"rm"),rmdir=equal(cmd,"rmdir");
    bool detail=false,all=false;
    if (equal(cmd,"df") || equal(cmd,"stat") || equal(cmd,"drivers")) {
        vga_write(c,cmd);
        if (me->sudo_allowed) {
            vga_write(c,": run with sudo, e.g. sudo ");
            vga_write(c,cmd);
            print_line(c,equal(cmd,"stat")?" PATH":"");
        } else print_line(c,": administrator privileges required.");
        return;
    }
    if (!ls&&!cd&&!cat&&!mkdir&&!touch&&!write&&!chmod&&!rm&&!rmdir) {
        vga_write(c,cmd);
        print_line(c,": not available in this session. Try help.");
        return;
    }
    if(ls && *arg=='-') {
        char *next=split(arg);
        for(unsigned i=1;arg[i];i++) {
            if(arg[i]=='a') all=true;
            else if(arg[i]=='l') detail=true;
            else goto denied;
        }
        arg=next;
    }
    char *extra="",*digits=arg;
    if(write) extra=split(arg);
    if(chmod) arg=split(arg);
    if(!*arg && !cd && !ls) {
        vga_write(c,"Usage: "); vga_write(c,cmd);
        print_line(c,write?" PATH TEXT":chmod?" MODE PATH":" PATH");
        return;
    }
    char p[SHELL_PATH_CAPACITY];
    if(!resolve_path(cwd,*arg?arg:(cd?s->home:"."),p) || !traverse(s,p)) goto denied;
    struct nullfs_entry e;
    bool exists=nullfs_lookup(p,&e);
    if((touch||mkdir||write) && !exists) {
        if(!can_create(s,p) || !nullfs_create_entry(p,mkdir?NULLFS_DIRECTORY:NULLFS_FILE,0))
            goto denied;
        unsigned mode=mkdir?0700:0600,uid=s->uid;
        if(!nf_attr(p,&mode,&uid,true)) {
            if(mkdir) (void)nullfs_rmdir(p); else (void)nullfs_unlink(p);
            goto denied;
        }
        if(write && !nullfs_write_file(p,extra,length(extra))) goto denied;
        return;
    }
    if(!exists) {
        vga_write(c,cmd); print_line(c,": path not found or unreadable.");return;
    }
    if(mkdir || touch) {
        vga_write(c,cmd); print_line(c,": entry already exists.");return;
    }
    if(cat && e.type==NULLFS_DIRECTORY) {print_line(c,"cat: path is a directory.");return;}
    if(cd && e.type!=NULLFS_DIRECTORY) {print_line(c,"cd: not a directory.");return;}
    bool dir=e.type==NULLFS_DIRECTORY;
    if (cd && dir && allowed_bits(s,p,1)) {copy_string(cwd,p);return;}
    if (ls && allowed_bits(s,p,dir?5:4)) {
        if(!nf_walk(c,p,"ls","",all,detail)) goto denied;
        return;
    }
    if (cat && !dir && allowed_bits(s,p,4)) {
        (void)file_commands(c,cwd,cmd,arg,input);
        return;
    }
    if (write && !dir && ancestor(s->home,p) && !protected_file(p) &&
        allowed_bits(s,p,2) && nullfs_write_file(p,extra,length(extra))) return;
    unsigned uid,mode;
    if (!nf_attr(p,&mode,&uid,false) || uid!=s->uid || !ancestor(s->home,p) ||
        equal(s->home,p)) goto denied;
    if(chmod && length(digits)==3) {
        mode=0;
        for(unsigned i=0;i<3;i++) {
            if(digits[i]<'0'||digits[i]>'7') goto denied;
            mode=mode*8+(unsigned)(digits[i]-'0');
        }
        if(nf_attr(p,&mode,&uid,true)) return;
    }
    if(((rm&&!dir)||(rmdir&&dir)) && can_create(s,p) && !ancestor(p,cwd)) {
        char confirm[8]={0};
        vga_write(c,"Remove entry? [y/N]: ");
        if(!input || !input(c,confirm,sizeof confirm,false) || !equal(confirm,"y")) return;
        if(dir?nullfs_rmdir(p):nullfs_unlink(p)) return;
    }
denied:
    vga_write(c,cmd);
    print_line(c,": access denied or filesystem operation failed.");
}

static bool policy_command(struct vga_console *c,const struct shell_session *s,char *arg)
{
    if(s->uid) {print_line(c,"Administrator only.");return true;}
    if(identity_load()!=ID_OK) {print_line(c,"Registry unavailable.");return true;}
    if(!*arg || equal(arg,"list")) {
        print_line(c,"Delegated users:");
        for(unsigned i=1;i<identity_count(false);i++) {
            const struct identity_record *u=identity_at(false,i);
            if(u->sudo_allowed) print_line(c,u->name);
        }
        return true;
    }
    char *name=split(arg);
    bool grant=equal(arg,"grant");
    const struct identity_record *u=identity_find(false,name);
    if((!grant&&!equal(arg,"revoke")) || !u || !u->id) {
        print_line(c,"Usage: sudoers list | grant NAME | revoke NAME");return true;
    }
    unsigned uid=u->id;
    if(!auth_event(grant?"grant-request":"revoke-request",s->uid,uid)) {
        print_line(c,"Audit unavailable; policy unchanged.");return true;
    }
    enum identity_result status=identity_grant(name,grant);
    identity_message(c,status);
    if(!auth_event(status!=ID_OK?"policy-failed":grant?"granted":"revoked",s->uid,uid))
        print_line(c,"Audit write failed.");
    return true;
}

static bool run_sudo(struct vga_console *c,char *cwd,const struct shell_session *s,
                     char *arg,struct system_config *cfg,shell_input_fn input)
{
    const struct identity_record *u=0;
    if(s->uid && identity_load()==ID_OK) u=identity_find(false,s->name);
    if(s->uid && (!u || u->id!=s->uid || !u->sudo_allowed || u->locked)) goto denied;
    if(equal(arg,"-l")) {
        print_line(c,"Allowed with sudo: id whoami ls cat stat df drivers mkdir touch");
        print_line(c,"Example: sudo df");
        return true;
    }
    char line[SHELL_LINE_CAPACITY];
    if(length(arg)>=sizeof line) goto denied;
    copy_string(line,arg);
    (void)split(arg);
    if(!equal(arg,"id")&&!equal(arg,"whoami")&&!equal(arg,"ls")&&
       !equal(arg,"cat")&&!equal(arg,"stat")&&!equal(arg,"df")&&
       !equal(arg,"drivers")&&!equal(arg,"mkdir")&&!equal(arg,"touch")) goto denied;
    if(s->uid) {
        char pw[ACCOUNT_PASSWORD_MAX+1]={0};
        bool ok=ask_secret(c,input,pw) && identity_verify(s->name,pw);
        crypto_wipe(pw,sizeof pw);
        if(!ok) goto denied;
    }
    char admin[ACCOUNT_NAME_MAX+1];
    if(!account_root_name(admin) || !auth_event("sudo-authorized",s->uid,0)) goto denied;
    struct shell_session once;
    root_session(&once,admin);
    (void)commands_execute(c,cwd,line,&once,cfg,input);
    crypto_wipe(&once,sizeof once);
    crypto_wipe(line,sizeof line);
    return true;
denied:
    (void)auth_event("sudo-denied",s->uid,0);
    print_line(c,"sudo: not authorized or authentication failed.");
    return true;
}

static bool access_command(struct vga_console *c,char *cwd,const struct shell_session *s,
                           char *cmd,char *arg,struct system_config *cfg,shell_input_fn input)
{
    if(equal(cmd,"sudoers")) return policy_command(c,s,arg);
    if(equal(cmd,"sudo")) return run_sudo(c,cwd,s,arg,cfg,input);
    if(equal(cmd,"authlog")) {
        if(s->uid || *arg) print_line(c,"Administrator only. Usage: authlog");
        else {
            uint32_t n=0;
            print_line(c,"Boot seconds | event | actor UID | target UID");
            if(nullfs_read_file(AUTH_PATH,logbuf,sizeof logbuf,&n)) output_text(c,logbuf,n);
            else print_line(c,"No readable audit log.");
        }
        return true;
    }
    if(!s->uid) return false;
    if(equal(cmd,"whoami")) print_line(c,s->name);
    else if(equal(cmd,"pwd")) print_line(c,cwd);
    else if(equal(cmd,"clear")) vga_clear(c);
    else if(equal(cmd,"id")) {
        if(equal(arg,"-u")) metric(c,"",s->uid);
        else if(equal(arg,"-g")) metric(c,"",s->gid);
        else {
            vga_write(c,"uid=");number(c,s->uid);vga_putc(c,'(');vga_write(c,s->name);
            vga_write(c,") gid=");number(c,s->gid);vga_putc(c,'(');vga_write(c,s->group);
            print_line(c,")");
        }
    } else if(equal(cmd,"help")) {
        print_line(c,"Identity: whoami id groups passwd logout su NAME sudo -l");
        print_line(c,"Files: pwd cd ls cat mkdir touch write nano chmod rm rmdir");
        print_line(c,"Terminal: echo clear help");
        print_line(c,"System: ast help | ast info | ast status | ast drivers");
    } else limited(c,cwd,s,cmd,arg,input);
    return true;
}

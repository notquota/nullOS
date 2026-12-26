/* NullCompat 9. No ambient FS access. Input, output and tty are explicit
 * launch capabilities. A single child shares open descriptions, not memory. */
static int gap9(void)
{
    for(unsigned i=0;i<FD9;i++) if(!active->fd[i]) return (int)i;
    return -24;
}
static int make9(unsigned kind,unsigned flags)
{
    int n=gap9();
    if(n<0) return n;
    for(unsigned i=0;i<FD9*2;i++){
        struct desc9 *d=active->group->desc+i;
        if(d->refs) continue;
        *d=(struct desc9){.refs=1,.kind=kind,.flags=flags};
        active->fd[n]=d;return n;
    }
    return -24;
}
static int match9(uint64_t path)
{
    if(!active->input) return -2;
    for(unsigned i=0;i<256;i++){
        char a,b;
        if(!ops.read(active->space,path+i,&a,1) ||
           !ops.read(active->space,INPUT89+8+i,&b,1)) return -14;
        if(a!=b) return -2;
        if(!a) return 0;
    }
    return -36;
}
static int lx_open(uint64_t path,uint64_t flags)
{
    struct io9 *out=active->group->out;
    if(flags&~UINT64_C(0x80643) || (flags&3)==3) return -22;
    if((flags&0x643) && !out) return -13;
    if((flags&512) && !(flags&3)) return -22;
    int rc=match9(path);if(rc) return rc;
    rc=make9(FILE9,flags);
    if(rc>=0 && (flags&512)){out->size=0;out->dirty=true;}
    return rc;
}
static bool refs9(unsigned kind)
{
    for(unsigned i=0;i<FD9*2;i++){
        struct desc9 *d=active->group->desc+i;
        if(d->refs && d->kind==kind) return true;
    }
    return false;
}
static int64_t rw9(struct desc9 *d,uint64_t addr,uint64_t n,bool write)
{
    uint8_t buf[512];
    struct group9 *g=active->group;
    if(!n) return 0;
    if(n>sizeof buf) n=sizeof buf;
    if(d->kind==IN9){
        if(write || !g->key) return -9;
        int k=g->key();if(k<0) return -11;
        buf[0]=k;return copyout813(active->space,addr,buf,1)?1:-14;
    }
    if(d->kind==CON9){
        if(!write) return -9;
        if(active->printed>=8192) return -27;
        if(n>WRITE_MAX) n=WRITE_MAX;
        if(n>8192-active->printed) n=8192-active->printed;
        int64_t r;
        if(!g->term) r=sys_write(addr,n);
        else{
            if(!ops.read(active->space,addr,buf,n)) return -14;
            for(unsigned i=0;i<n;i++) g->term(buf[i]);
            r=n;
        }
        if(r>0) active->printed+=r;
        return r;
    }
    if(d->kind==PW9 || d->kind==PR9){
        if(write!=(d->kind==PW9)) return -9;
        if(write){
            if(!refs9(PR9)) return -32;
            if(n>PIPE9-g->count) return -11;
            if(!ops.read(active->space,addr,buf,n)) return -14;
            for(unsigned i=0;i<n;i++) g->pipe[(g->head+g->count++)%PIPE9]=buf[i];
        }else{
            if(!g->count) return refs9(PW9)?-11:0;
            if(n>g->count) n=g->count;
            for(unsigned i=0;i<n;i++) buf[i]=g->pipe[(g->head+i)%PIPE9];
            if(!copyout813(active->space,addr,buf,n)) return -14;
            g->head=(g->head+n)%PIPE9;g->count-=n;
        }
        return n;
    }
    struct io9 *o=g->out;
    uint64_t len=o?o->size:active->bytes;
    if(write){
        if(!o || !(d->flags&3)) return -9;
        uint64_t pos=d->flags&1024?len:d->pos;
        if(pos>=OUT9) return -27;
        if(n>OUT9-pos) n=OUT9-pos;
        if(!ops.read(active->space,addr,buf,n)) return -14;
        while(o->size<pos) o->data[o->size++]=0;
        for(unsigned i=0;i<n;i++) o->data[pos+i]=buf[i];
        d->pos=pos+n;o->dirty=true;
        if(o->size<d->pos) o->size=d->pos;
    }else{
        if((d->flags&3)==1) return -9;
        if(d->pos>=len) return 0;
        if(n>len-d->pos) n=len-d->pos;
        if(!o && !ops.read(active->space,INPUT89+264+d->pos,buf,n)) return -14;
        if(!copyout813(active->space,addr,o?o->data+d->pos:buf,n)) return -14;
        d->pos+=n;
    }
    return n;
}
static int stat9(unsigned kind,uint64_t addr)
{
    uint64_t v[18]={0};
    bool reg=kind==FILE9;
    struct io9 *o=active->group->out;
    v[0]=1;v[1]=kind;v[2]=1;
    v[3]=reg?(o?0100600:0100400):(kind==PR9 || kind==PW9?0010600:0020600);
    v[6]=reg?(o?o->size:active->bytes):0;v[7]=4096;v[8]=(v[6]+511)/512;
    return copyout813(active->space,addr,v,sizeof v)?0:-14;
}
static int64_t fork9(struct user_frame *f)
{
    if(!clone_cb || active->parent || active->child || next_id>=INT32_MAX) return -11;
    for(unsigned i=0;i<USER_TASK_MAX;i++){
        struct task *ch=tasks+i;
        if(ch->info.state!=USER_UNUSED) continue;
        void *s=clone_cb(active->space);
        if(!s) return -12;
        *ch=*active;ch->space=s;
        ch->parent=active->info.id;active->child=ch->info.id=next_id++;
        ch->info.state=USER_READY;ch->frame=*f;ch->frame.rax=0;
        for(unsigned j=0;j<FD9;j++) if(ch->fd[j]) ch->fd[j]->refs++;
        return ch->info.id;
    }
    return -11;
}
/* Keep the same capabilities and per-call budget as scalar I/O. */
static int64_t vector_io(struct desc9 *d,uint64_t vec,uint64_t count,bool write)
{
    if(count>1024) return -22;
    int64_t total=0;
    for(unsigned i=0;i<count && total<512;i++){
        uint64_t pair[2];
        if(!ops.read(active->space,vec,pair,sizeof pair)) return total?total:-14;
        vec+=sizeof pair;
        if(!pair[1]) continue;
        uint64_t left=512-total;
        int64_t n=rw9(d,pair[0],pair[1]<left?pair[1]:left,write);
        if(n<0) return total?total:n;
        total+=n;
        if((uint64_t)n<pair[1]) break;
    }
    return total;
}
static int64_t lx_call(struct user_frame *f)
{
    uint64_t nr=f->rax,a=f->rdi,b=f->rsi,c=f->rdx;
    struct desc9 *d=a<FD9?active->fd[a]:0;
    struct group9 *g=active->group;
    int r;
    switch(nr){
    case 0:case 1: return d?rw9(d,b,c,nr==1):-9;
    case 2:return lx_open(a,b);
    case 3:if(!d) return -9;close9(active,a);return 0;
    case 4:case 6:r=match9(a);return r?r:stat9(FILE9,b);
    case 5:return d?stat9(d->kind,b):-9;
    case 8:{
        if(!d) return -9;
        if(d->kind!=FILE9) return -29;
        if(c>2) return -22;
        int64_t base=c==0?0:c==1?d->pos:g->out?g->out->size:active->bytes;
        int64_t delta=(int64_t)b;
        if(delta < -base || delta>INT64_MAX-base) return -22;
        return d->pos=base+delta;
    }
    case 16:{
        if(!d) return -9;
        if((d->kind!=IN9 && d->kind!=CON9) || b!=0x5413) return -25;
        const uint16_t dims[4]={25,80,0,0};
        return copyout813(active->space,c,dims,8)?0:-14;
    }
    case 17:case 18:{
        if(!d) return -9;
        if(d->kind!=FILE9) return -29;
        if(f->r10>INT64_MAX) return -22;
        /* A positional operation must leave all dup/fork offsets intact. */
        struct desc9 local=*d;
        local.pos=f->r10;
        return rw9(&local,b,c,nr==18);
    }
    case 19:case 20:return d?vector_io(d,b,c,nr==20):-9;
    case 22:case 293:{
        if(nr==293 && (b&~UINT64_C(0x80800))) return -22;
        if(refs9(PR9) || refs9(PW9)) return -24;
        int ends[2];
        ends[0]=make9(PR9,0);if(ends[0]<0) return -24;
        ends[1]=make9(PW9,0);
        if(ends[1]<0){close9(active,ends[0]);return -24;}
        if(!copyout813(active->space,a,ends,sizeof ends)){
            close9(active,ends[0]);close9(active,ends[1]);return -14;
        }
        g->head=g->count=0;return 0;
    }
    case 32:case 33:
        if(!d) return -9;
        if(nr==32){r=gap9();if(r<0) return r;b=r;}
        if(b>=FD9) return -9;
        if(a!=b){close9(active,b);active->fd[b]=d;d->refs++;}
        return b;
    case 39:case 186:return active->info.id;
    case 57:return fork9(f);
    case 61:{
        struct task *ch=active->child?find(active->child):0;
        if(!ch || ((int32_t)a!=-1 && a!=active->child)) return -10;
        if(c>1 || f->r10) return -22;
        if(ch->info.state!=USER_EXITED) return c?0:-11;
        uint32_t status=ch->info.status<0?11:((unsigned)ch->info.status&255)<<8;
        if(b && !copyout813(active->space,b,&status,4)) return -14;
        int64_t id=ch->info.id;
        ops.destroy(ch->space);*ch=(struct task){0};active->child=0;return id;
    }
    case 63:{
        static const char uts[6][65]={"NullOS","localhost","14.4","NullCompat","x86_64",""};
        return copyout813(active->space,a,uts,sizeof uts)?0:-14;
    }
    case 72: /* fcntl */
        if(!d) return -9;
        if(b==3) return d->kind==CON9 || d->kind==PW9?1:d->flags&~UINT64_C(0x80240);
        if(b!=0 || c>=FD9) return -22;
        for(unsigned i=c;i<FD9;i++) if(!active->fd[i]){
            active->fd[i]=d;d->refs++;return i;
        }
        return -24;
    case 110:return active->parent;
    case 257:return (int32_t)a==-100?lx_open(b,c):-9;
    case 262:
        if((int32_t)a!=-100 || f->r10) return -22;
        r=match9(b);return r?r:stat9(FILE9,c);
    default:return -38;
    }
}
static bool lx_resume(struct user_frame *f)
{
    f->rip+=2;f->rcx=f->rip;f->r11=f->rflags;
    if(f->rax==60 || f->rax==231){
        active->info.status=f->rdi&255;return switch_task(f,true);
    }
    if(f->rax==24){f->rax=0;return switch_task(f,false);}
    int64_t rc=lx_call(f);
    if(f->rax==61 && rc==-11){f->rip-=2;return switch_task(f,false);}
    f->rax=rc;return true;
}

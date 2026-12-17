/* Synchronous, single-owner TLS transport on client 0. The other slots
 * retain their one-request interface. No packet data is handed to userspace. */
static uint8_t inbox12[65536] __attribute__((section(".data")))={0};
static uint64_t since12 __attribute__((section(".data")))=0;
static bool live12(void)
{
    return job.mode==3 && job.state!=J_IDLE && job.state!=J_DONE &&
        net4.up && eth_link() && L.ip==job.local && timer_ticks()-since12<90000;
}
void stream12_close(void)
{
    if(selected || job.mode!=3) return;
    if(job.state==J_DATA && !job.remote_fin)
        (void)tx77(F_RST|F_ACK,job.next,0,0);
    for(unsigned i=0;i<sizeof inbox12;i++)inbox12[i]=0;
    job=(Job){0};
}
/* The caller owns the outgoing bytes until fully acknowledged. */
static int send12(unsigned flags,const uint8_t *p,unsigned n)
{
    job.next+=n+((flags&F_SYN)?1:0);
    for(unsigned tries=0;tries<5 && live12();tries++){
        unsigned left=job.next-job.una;
        if(!left) return 1;
        if(!tx77(flags,job.una,p?p+n-left:0,p?left:0)) return 0;
        uint64_t start=timer_ticks();
        while(live12() && timer_ticks()-start<(60u<<tries)){
            if(job.una==job.next) return 1;
            wait77();
        }
    }
    return 0;
}
const char *stream12_open(IP addr)
{
    if(selected || socket_count()) return "TCP client busy.";
    unsigned ignored;
    const char *e=route77(addr,443,inbox12,sizeof inbox12,&ignored);
    if(e) return e;
    job.mode=3; job.state=J_SYN; job.una=job.next=jitter77();
    since12=timer_ticks();
    if(!send12(F_SYN,0,0) || job.state!=J_DATA || !job.mss){
        stream12_close();return "TCP connect to HTTPS failed.";
    }
    return 0;
}
int stream12_send(void *ctx,const unsigned char *buf,size_t len)
{
    (void)ctx;
    if(!live12() || job.remote_fin || !len) return -1;
    unsigned count=len>job.mss?job.mss:(unsigned)len;
    return send12(F_ACK|F_PUSH,buf,count)?(int)count:-1;
}
int stream12_recv(void *ctx,unsigned char *buf,size_t len)
{
    (void)ctx;
    uint64_t start=timer_ticks();
    while(!job.used && live12() && !job.remote_fin && timer_ticks()-start<1000) wait77();
    if(!job.used || !live12() || !len) return -1;
    unsigned n=len>job.used?job.used:(unsigned)len;
    for(unsigned i=0;i<n;i++) buf[i]=inbox12[(job.head12+i)&65535u];
    unsigned before=job.used;
    job.head12=(job.head12+n)&65535u;
    job.used-=n;
    if(before>=49152 && job.used<49152 && !job.remote_fin) (void)tx77(F_ACK,job.next,0,0);
    return (int)n;
}

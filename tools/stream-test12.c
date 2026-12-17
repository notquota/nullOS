/* Simulated NIC: exercise the guest TCP state machine, not host sockets. */
#define NULLOS_77_TEST 1
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include "kernel/drivers/dhcp.c"
static unsigned waiting,syns,seq,ack,ticks;
static uint8_t mac12[6]={2,0,0,0,0,1};
uint64_t timer_ticks(void){return ticks++;}
const char *eth_up(void){return 0;}
void eth_stop(void){}
bool eth_link(void){return true;}
const uint8_t *eth_mac(void){return mac12;}
bool eth_send(const uint8_t *data,unsigned n){
    const uint8_t *p=data+34;
    unsigned header=(p[12]>>4)*4;
    if(p[13]&F_SYN){
        if(!syns++)return true;
        seq=100;ack=g32(p+4)+1;waiting=F_ACK|F_SYN;
    }else if(n>34+header){
        seq=clients[0].j.rx;ack=g32(p+4)+n-34-header;waiting=F_ACK;
    }
    return true;
}
static unsigned build(uint8_t *f,unsigned flags,unsigned at,unsigned count){
    Job *j=&clients[0].j;
    memset(f,0,54+count);
    w16(f+12,0x800);uint8_t *h=f+14,*p=h+20;
    h[0]=0x45;h[8]=64;h[9]=6;w16(h+2,40+count);
    w32(h+12,j->remote);w32(h+16,j->local);w16(h+10,check(h,20,0));
    w16(p,443);w16(p+2,j->port);w32(p+4,at);w32(p+8,ack);
    p[12]=80;p[13]=flags;w16(p+14,16384);
    for(unsigned i=0;i<count;i++)p[20+i]=(uint8_t)(at-101+i);
    w16(p+16,check(p,count+20,pseudo77(6,count+20)));
    return 54+count;
}
unsigned eth_recv(uint8_t *f,unsigned cap){
    if(!waiting)return 0;
    assert(cap>=54);
    unsigned flags=waiting;waiting=0;
    return build(f,flags,seq,0);
}
int main(void){
    net4.up=true;net4.expires=s.renew=s.rebind=10000000;s.phase=BOUND;
    L.ip=0x0a00020f;L.mask=0xffffff00;L.gw=0x0a000202;
    net4.arp[0]=(Neighbor){.ip=L.gw,.mac={2,0,0,0,0,2},.until=99999};
    assert(!stream12_open(0x08080808) && syns==2);
    uint8_t buf[1200]={0};
    assert(stream12_send(0,buf,200)==200);
    for(unsigned i=0;i<240;i++){
        unsigned at=101+1000*i;
        receive(build(s.in,F_ACK,at+20,100));
        receive(build(s.in,F_ACK,at,1000));
        receive(build(s.in,F_ACK,at,1000));
        assert(stream12_recv(0,buf,sizeof buf)==1000);
        for(unsigned k=0;k<1000;k++)assert(buf[k]==(uint8_t)(at-101+k));
    }
    receive(build(s.in,F_ACK|F_FIN,240101,0));
    assert(stream12_recv(0,buf,1)<0);
    stream12_close();assert(clients[0].j.state==J_IDLE);
    puts("PASS: simulated Ethernet, SYN retry, duplicate/out-of-order data, circular buffer, FIN");
}

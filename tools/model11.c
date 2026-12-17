/* Host model: the production slot writer with RAM instead of ATA I/O. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "kernel/drivers/ata.h"
#include "kernel/security/slot11.h"
uint64_t boot_tag11,boot_id11=12345;
static uint8_t disk[ATA_FS_START*512],ram[SPAN11*512],candidate[SPAN11*512];
static uint8_t *a=disk+BASE11*512,*b=disk+(BASE11+SPAN11)*512;
static int fault=-1,alter,failnet;
static unsigned writes,held;
bool ata_read_sector(uint32_t lba,void *out)
{
    assert(lba<ATA_FS_START);
    memcpy(out,disk+lba*512,512);return true;
}
static bool write_internal11(uint32_t lba,const void *data,bool flush)
{
    unsigned running=(unsigned)(boot_tag11>>32)-MAGIC11;
    assert(lba<ATA_FS_START && lba>=BASE11 && (lba-BASE11)/SPAN11==(running^1u));
    if(!((lba-BASE11)%SPAN11)) assert(flush);
    if((int)writes++==fault) return false;
    memcpy(disk+lba*512,data,512);
    if(alter && (lba-BASE11)%SPAN11==3) disk[lba*512]^=1;
    return true;
}
#include "kernel/drivers/slots11.inc"
bool pmm_run11(unsigned n,uint64_t *addr){
    assert(!held && n*4096<=sizeof ram);held=n;*addr=(uintptr_t)ram;return true;
}
bool pmm_free_page(uint64_t address){
    assert(held && address>=(uintptr_t)ram && address<(uintptr_t)(ram+sizeof ram));
    held--;return true;
}
static void show(void *c,const char *s,unsigned p){(void)c;assert(s && p<=100);}
static bool pull(void *ctx,unsigned serial,unsigned block,uint8_t *out,unsigned size){
    (void)ctx;
    assert(serial==be713(candidate+20) && block*65536+size<=LIMIT11);
    memcpy(out,candidate+HEADER11+block*65536,size);
    if(failnet==1) out[0]^=1;
    return failnet!=2;
}
static void load(const char *file,uint8_t *dst){
    FILE *f=fopen(file,"rb");assert(f);
    size_t n=fread(dst,1,SPAN11*512,f);assert(n>HEADER11 && fgetc(f)==EOF);fclose(f);
    const uint8_t *r=row11(dst);
    assert(r && n==be713(r+28)+HEADER11 && kernel11(r,dst+HEADER11));
}
static int pick(unsigned key){unsigned n=0;return choose11(a,b,key,&n);}
static void stage(int ok,int expect){
    bool pending=false;writes=0;
    const char *why=boot_stage11(candidate+16,little11(candidate+8),pull,show,NULL,&pending);
    if((!why)!=ok) fprintf(stderr,"Unexpected result: %s\n",why?why:"success");
    assert((!why)==ok && pending==expect && !held);
}
int main(int argc,char **argv){
    assert(argc==4);
    load(argv[1],a);load(argv[2],candidate);
    unsigned old=be713(a+20),next=be713(candidate+20);
    assert(pick(0)==0 && pick('B')==0);
    a[8]^=128;assert(pick(0)==-1);a[8]^=128;
    a[16+little11(a+8)-1]^=1;assert(pick(0)==-1);a[16+little11(a+8)-1]^=1;
    stage(0,0);assert(!writes);
    boot_tag11=((uint64_t)MAGIC11<<32)|old;
    stage(0,0);assert(!writes);
    memcpy(disk+33*512,"NULVDI11",8);memcpy(disk+33*512+8,&boot_id11,8);
    for(failnet=2;failnet;failnet--){stage(0,0);assert(!writes);}
    a[HEADER11]^=1;stage(0,0);assert(!writes);a[HEADER11]^=1;
    int sectors=be713(row11(candidate)+28)/512;
    int faults[]={0,2,sectors+1,sectors+2,sectors+3};
    for(unsigned k=0;k<sizeof faults/sizeof *faults;k++){
        fault=faults[k];stage(0,0);assert(pick(0)==0);
    }
    fault=-1;alter=1;stage(0,0);assert(pick(0)==0);alter=0;
    stage(1,1);assert(writes==(unsigned)sectors+4);
    assert(pick(0)==1 && pick('A')==0 && pick('B')==1);
    stage(1,1);assert(!writes);
    b[HEADER11+40]^=1;assert(pick(0)==0);stage(1,1);assert(writes && pick(0)==1);
    boot_tag11=((uint64_t)(MAGIC11+1)<<32)|next;
    stage(1,0);assert(!writes);
    unsigned fallback;assert(!boot_fallback12(&fallback) && fallback==0 && !writes);
    a[HEADER11]^=1;assert(boot_fallback12(&fallback) && !writes);a[HEADER11]^=1;
    load(argv[1],candidate);stage(0,0);assert(!writes);
    load(argv[3],candidate);stage(1,1);assert(writes && pick(0)==0 && pick('B')==1);
    Boot11 info;assert(boot_info11(&info) && info.running==1 && info.revision[0]>next);
    puts("PASS: A -> B -> A, bad signature/length, wrong disk, network, torn writes, readback, manual fallback, downgrade, retry");
}

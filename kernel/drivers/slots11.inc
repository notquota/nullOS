/* Private to ata.c: callers can supply only a signed catalog and a reader.
 * There is deliberately no public write-to-boot-area interface. */
#include "boot11.h"
#include "../mm/pmm.h"
#include "../security/slot11.h"
extern uint64_t boot_tag11,boot_id11;
_Static_assert(BASE11+2*SPAN11==ATA_FS_START,"A/B must end at NullFS");
static unsigned current11(void){return (unsigned)(boot_tag11>>32)-MAGIC11;}
bool boot_vdi11(void){return current11()<2 && (unsigned)boot_tag11 && boot_id11;}
static unsigned base11(unsigned slot){return BASE11+slot*SPAN11;}
static bool read_back11(unsigned slot,unsigned offset,uint8_t *out,unsigned n)
{
    if(slot>1 || offset>=SPAN11 || n>SPAN11-offset) return false;
    for(unsigned i=0;i<n;i++)
        if(!ata_read_sector(base11(slot)+offset+i,out+512*i)) return false;
    return true;
}
typedef struct { uint8_t h[2][HEADER11]; const uint8_t *row[2]; } Pair11;
static bool pair11(Pair11 *p,Boot11 *info)
{
    uint8_t marker[512];
    if(!boot_vdi11() || !ata_read_sector(33,marker) ||
       !crypto_equal(marker,(const uint8_t *)"NULVDI11",8) ||
       !crypto_equal(marker+8,(const uint8_t *)&boot_id11,8)) return false;
    info->running=current11();
    for(unsigned i=0;i<2;i++){
        if(!read_back11(i,0,p->h[i],3)) return false;
        p->row[i]=row11(p->h[i]);
        info->revision[i]=p->row[i]?be713(p->row[i]+24):0;
    }
    return info->revision[info->running]==(unsigned)boot_tag11;
}
bool boot_info11(Boot11 *out)
{
    Pair11 p;
    return pair11(&p,out);
}
static bool store11(unsigned slot,unsigned offset,const uint8_t *data,bool flush)
{
    if(!boot_vdi11() || slot!=(current11()^1u) || offset>=SPAN11) return false;
    return write_internal11(base11(slot)+offset,data,flush);
}
static bool matches11(unsigned slot,const uint8_t *r,uint8_t *buf,progress11 show,void *ctx,const char *phase_name)
{
    if(!r || slot>1)return false;
    unsigned count=be713(r+28)/512,prev=0;
    if(!count || count>SPAN11-3)return false;
    if(show)show(ctx,phase_name,0);
    for(unsigned i=0;i<count;){
        unsigned n=count-i>32?32:count-i;
#ifdef REAL_ATA12
        if(!burst12(base11(slot)+3+i,buf+512*i,n,false))return false;
#else
        if(!read_back11(slot,3+i,buf+512*i,n))return false;
#endif
        i+=n;
        unsigned pct=99*i/count;
        if(show && pct!=prev){show(ctx,phase_name,pct);prev=pct;}
    }
    if(!kernel11(r,buf))return false;
    if(show)show(ctx,phase_name,100);
    return true;
}
const char *boot_fallback12(unsigned *slot)
{
    Pair11 p;Boot11 info;
    if(!pair11(&p,&info))return "Boot from the signed VDI first.";
    unsigned i=info.running^1u;
    if(!p.row[i] || info.revision[i]>=info.revision[info.running])return "No older signed slot.";
    unsigned pages=(be713(p.row[i]+28)+4095)/4096;
    uint64_t address;
    if(!pmm_run11(pages,&address))return "Insufficient contiguous memory.";
    bool ok=matches11(i,p.row[i],(uint8_t *)(uintptr_t)address,0,0,0);
    for(unsigned j=0;j<pages;j++)(void)pmm_free_page(address+4096ull*j);
    *slot=i;
    return ok?0:"Fallback image failed verification.";
}
static const char *transfer11(Pair11 *p,Boot11 *info,const uint8_t *r,
    const uint8_t *cat,unsigned n,uint8_t *buf,pull11 pull,progress11 show,void *ctx)
{
    unsigned src=info->running,dst=src^1u,serial=be713(r+24),size=be713(r+28);
    if(info->revision[dst]==serial){
        
        if(matches11(dst,r,buf,show,ctx,"Checking previously staged image")) return 0;
    }
    
    if(!matches11(src,p->row[src],buf,show,ctx,"Checking running slot on disk")) return "Running kernel copy damaged; no write attempted.";
    unsigned prev=0;
    show(ctx,"Downloading signed ISO",0);
    for(unsigned off=0;off<size;){
        unsigned part=size-off>65536?65536:size-off;
        if(!pull(ctx,serial,off/65536,buf+off,part)) return "Download failed. Check release source and network.";
        off+=part;
        unsigned pct=100*off/size;
        if(pct!=prev){show(ctx,"Downloading signed ISO",pct);prev=pct;}
    }
    if(!kernel11(r,buf)) return "Rejected ISO hash, layout, checksum or kernel ABI.";
    uint8_t h[HEADER11]={0},check[HEADER11];
    /* Invalidate the inactive header and flush before changing its payload. */
    if(!store11(dst,0,h,true) || !read_back11(dst,0,check,1) || !crypto_equal(check,h,512))
        return "Cannot invalidate inactive slot.";
    unsigned count=size/512;
    prev=0;show(ctx,"Writing inactive slot",0);
    if(dst!=(current11()^1u) || count>SPAN11-3)return "Slot bounds rejected.";
    for(unsigned i=0;i<count;){
#ifdef REAL_ATA12
        unsigned nsec=count-i>32?32:count-i;
        if(!burst12(base11(dst)+3+i,buf+i*512,nsec,true))return "Slot burst write failed.";
        i+=nsec;
        if(i==count && !ata_sync12())return "Slot flush failed.";
#else
        if(!store11(dst,i+3,buf+i*512,i+1==count)) return "Slot write failed.";
        i++;
#endif
        unsigned pct=i*100/count;
        if(pct!=prev){show(ctx,"Writing inactive slot",pct);prev=pct;}
    }
    
    if(!matches11(dst,r,buf,show,ctx,"Verifying disk readback")) return "Slot readback failed.";
    for(unsigned j=0;j<8;j++) h[j]="NULAB011"[j];
    h[8]=(uint8_t)n;h[9]=(uint8_t)(n>>8);
    for(unsigned j=0;j<n;j++) h[16+j]=cat[j];
    if(!store11(dst,1,h+512,false) || !store11(dst,2,h+1024,true) ||
       !store11(dst,0,h,true) || !read_back11(dst,0,check,3) || !crypto_equal(h,check,HEADER11))
        return "Commit uncertain. Check ast boot status before reboot.";
    show(ctx,"Verifying disk readback",100);
    return 0;
}
const char *boot_stage11(const uint8_t *cat,unsigned n,pull11 pull,progress11 show,
                         void *ctx,bool *pending)
{
    Pair11 p;Boot11 info;
    *pending=false;
    const uint8_t *r=system11(cat,n);
    if(!r) return "Invalid signed system row or ISO too large.";
    if(!pair11(&p,&info)) return "Boot disk or running header mismatch.";
    unsigned serial=be713(r+24),size=be713(r+28);
    for(unsigned i=0;i<2;i++){
        if(!p.row[i]) continue;
        if(serial<info.revision[i]) return "Refusing older system release.";
        if(serial==info.revision[i] && (little11(p.h[i]+8)!=n || !crypto_equal(cat,p.h[i]+16,n)))
            return "Conflicting signed release.";
        if(be713(p.row[i]+28)>size) size=be713(p.row[i]+28);
    }
    unsigned other=info.running^1u;
    /* An app-only release should not wear out the fallback slot. If a
     * different newer candidate is pending, supersede it with this release. */
    if(crypto_equal(p.row[info.running]+32,r+32,32) &&
       (info.revision[other]<=info.revision[info.running] ||
        crypto_equal(p.row[other]+32,r+32,32))) return 0;
    uint64_t address;
    unsigned pages=(size+4095)/4096;
    if(!pmm_run11(pages,&address)) return "Not enough contiguous RAM for ISO.";
    const char *why=transfer11(&p,&info,r,cat,n,(uint8_t *)(uintptr_t)address,pull,show,ctx);
    for(unsigned j=0;j<pages;j++) (void)pmm_free_page(address+4096ull*j);
    *pending=!why;
    return why;
}

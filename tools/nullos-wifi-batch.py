#!/usr/bin/env python3
"""NullOS Wi-Fi batch: QCA9377 BMI framing + opt-in VirtualBox COM1 Windows helper.
Run from a 7.6.4 tree: python3 tools/nullos-wifi-batch.py
No device DMA or native Wi-Fi association is enabled. No automatic host changes.
"""
from pathlib import Path
import os, sys, subprocess, re, tempfile
if not Path("kernel/shell/net.inc").is_file():
    raise SystemExit("Run from the NullOS root after 7.6.4.")
host=r'''#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <wlanapi.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>
#include <stdarg.h>

static HANDLE wlan;
static GUID nic;
static char reply[4096], text[270];
static WCHAR saved[99][256];
static unsigned count;

static void line(const char *fmt,...) {
    char b[360];
    va_list args;
    va_start(args,fmt);
    vsnprintf(b,sizeof b,fmt,args);
    va_end(args);
    if (strlen(reply)+strlen(b)+4 < sizeof reply) {
        strcat(reply,b); strcat(reply,"\n");
    }
}
static const char *name(const WCHAR *p) {
    unsigned i=0;
    for (; i<255 && p[i]; ++i)
        text[i]=(p[i]>=32 && p[i]<127)?(char)p[i]:'?';
    text[i]=0;
    return text;
}
static void status(void) {
    DWORD n=0;
    PVOID ptr=NULL;
    DWORD e=WlanQueryInterface(wlan,&nic,wlan_intf_opcode_current_connection,
                               NULL,&n,&ptr,NULL);
    if (e==ERROR_INVALID_STATE) {line("Windows: disconnected");return;}
    if (e) {line("Windows WLAN error %lu",(unsigned long)e);return;}
    WLAN_CONNECTION_ATTRIBUTES *a=ptr;
    if (n>=sizeof *a && a->isState==wlan_interface_state_connected)
        line("Connected: %s",name(a->strProfileName));
    else line("Windows: not connected yet.");
    WlanFreeMemory(ptr);
}
static DWORD run(char op,unsigned id) {
    DWORD e;
    if (op=='S') {status();return 0;}
    if (op=='L') {
        e=WlanScan(wlan,&nic,NULL,NULL,NULL);
        if(e) return e;
        Sleep(4000);
        WLAN_AVAILABLE_NETWORK_LIST *l=NULL;
        e=WlanGetAvailableNetworkList(wlan,&nic,0,NULL,&l);
        if(e) return e;
        for (DWORD i=0;i<l->dwNumberOfItems && i<32;i++) {
            WLAN_AVAILABLE_NETWORK *a=&l->Network[i];
            DOT11_SSID *s=&a->dot11Ssid;
            unsigned j=0;
            for (;j<s->uSSIDLength && j<32;j++) {
                unsigned x=s->ucSSID[j];
                text[j]=(x>=32 && x<127)?(char)x:'?';
            }
            text[j]=0;
            line("%3u%% %-8s %-6s %s",(unsigned)a->wlanSignalQuality,
                a->bSecurityEnabled?"secured":"open",
                a->strProfileName[0]?"saved":"-",j?text:"<hidden>");
        }
        if (!l->dwNumberOfItems) line("No networks returned.");
        WlanFreeMemory(l);
        return 0;
    }
    if (op=='P') {
        WLAN_PROFILE_INFO_LIST *l=NULL;
        count=0;
        e=WlanGetProfileList(wlan,&nic,NULL,&l);
        if(e) return e;
        while(count<l->dwNumberOfItems && count<99) {
            memcpy(saved[count],l->ProfileInfo[count].strProfileName,sizeof saved[0]);
            saved[count][255]=0;
            line("%02u  %.32s",count+1,name(saved[count]));
            count++;
        }
        if (!count) line("No saved Windows profiles.");
        WlanFreeMemory(l);
        return 0;
    }
    if (op!='C' && op!='D' && op!='F') return ERROR_INVALID_PARAMETER;
    if (op!='D' && (!id || id>count)) {line("Run ast wifi host saved first.");return 0;}
    WCHAR *profile=op=='D'?NULL:saved[id-1];
    const char *action=op=='D'?"DISCONNECT":op=='F'?"DELETE PROFILE":"CONNECT";
    printf("Windows Wi-Fi: %s %s\n",action,profile?name(profile):"");
    if (profile && strchr(text,'?')) {
        line("Ambiguous name. Manage this profile in Windows.");return 0;
    }
    ULONGLONG start=GetTickCount64();
    char answer[32];
    const char *confirm=op=='F'?"DELETE":"YES";
    printf("Type %s within 25s to approve: ",confirm);fflush(stdout);
    if (!fgets(answer,sizeof answer,stdin)) return ERROR_CANCELLED;
    answer[strcspn(answer,"\r\n")]=0;
    if (strcmp(answer,confirm) || GetTickCount64()-start>25000) {
        line("Cancelled or expired.");return 0;
    }
    if (op=='F') {
        e=WlanDeleteProfile(wlan,&nic,profile,NULL);
        if (!e) {count=0;line("Deleted from Windows. Refresh saved list.");}
        return e;
    }
    if (op=='D') e=WlanDisconnect(wlan,&nic,NULL);
    else {
        WLAN_CONNECTION_PARAMETERS p={0};
        p.wlanConnectionMode=wlan_connection_mode_profile;
        p.strProfile=profile;
        p.dot11BssType=dot11_BSS_type_infrastructure;
        e=WlanConnect(wlan,&nic,&p,NULL);
    }
    if (!e) {line("Request accepted; check status again if pending.");Sleep(1800);status();}
    return e;
}
int main(void) {
    DWORD version;
    DWORD err=WlanOpenHandle(2,NULL,&version,&wlan);
    if (err) {printf("WLAN open error %lu\n",(unsigned long)err);return 1;}
    WLAN_INTERFACE_INFO_LIST *l=NULL;
    err=WlanEnumInterfaces(wlan,NULL,&l);
    if (err) {printf("Adapter error %lu\n",(unsigned long)err);return 1;}
    DWORD i=0;
    while(i<l->dwNumberOfItems && !wcsstr(l->InterfaceInfo[i].strInterfaceDescription,L"QCA9377")) i++;
    if (i==l->dwNumberOfItems) {puts("QCA9377 not found.");return 1;}
    nic=l->InterfaceInfo[i].InterfaceGuid;
    WlanFreeMemory(l);
    puts("Share network and profile names with this trusted VM? Type SHARE:");
    char a[32];
    if (!fgets(a,sizeof a,stdin) || strcmp(a,"SHARE\n")) return 1;
    HANDLE pipe=CreateFileW(L"\\\\.\\pipe\\NullOSWiFi",GENERIC_READ|GENERIC_WRITE,
        0,NULL,OPEN_EXISTING,SECURITY_SQOS_PRESENT|SECURITY_IDENTIFICATION,NULL);
    if (pipe==INVALID_HANDLE_VALUE) {
        printf("Pipe error %lu. Start the VM first.\n",(unsigned long)GetLastError());return 1;
    }
    puts("Ready. Leave this window open.");
    char b[13],ch;
    DWORD n;unsigned k=0;
    while (ReadFile(pipe,&ch,1,&n,NULL) && n==1) {
        if (ch!='\n') {if(k<13)b[k++]=ch;continue;}
        unsigned len=k;k=0;
        if (len!=12 || b[0]!='W' || b[10]<'0'||b[10]>'9'||b[11]<'0'||b[11]>'9') continue;
        b[12]=0;
        if (strspn(b+1,"0123456789abcdef")!=8 || !strchr("SLPCDF",b[9]) || !b[9]) continue;
        snprintf(reply,sizeof reply,"%.9s\n",b);
        err=run(b[9],10*(b[10]-'0')+b[11]-'0');
        if(err) line("Windows WLAN error %lu",(unsigned long)err);
        strcat(reply,".\n");
        DWORD bytes=(DWORD)strlen(reply);
        if(!WriteFile(pipe,reply,bytes,&n,NULL) || n!=bytes) break;
    }
    CloseHandle(pipe);
    WlanCloseHandle(wlan,NULL);
    return 0;
}
'''
guest=r'''#include "../arch/x86_64/io.h"
#include "../drivers/ipv4.h"
#include "../drivers/wifi/ath10k/bmi.h"

static void wifi_host(struct vga_console *c,char *arg)
{
    char *val=split(arg);
    char op=equal(arg,"status")?'S':equal(arg,"scan")?'L':
            equal(arg,"saved")?'P':equal(arg,"connect")?'C':
            equal(arg,"disconnect")?'D':equal(arg,"forget")?'F':0;
    unsigned id=0;
    bool needs=op=='C'||op=='F';
    if(needs) {
        while(*val>='0' && *val<='9' && id<100) id=id*10+(*val++-'0');
    }
    if(!op || *val || (needs && (!id || id>99))) {
        print_line(c,"ast wifi host status|scan|saved|connect N|disconnect|forget N");
        return;
    }
    enum { U=0x3f8 };
    if(inb(U+5)==255){print_line(c,"COM1 unavailable.");return;}
    outb(U+3,3);outb(U+1,0);outb(U+3,128);
    outb(U,12);outb(U+1,0);outb(U+3,3);
    outb(U+2,7);outb(U+4,3);
    static uint32_t seq __attribute__((section(".data")))=0;
    char req[13]="W00000000S00\n";
    uint32_t tag=++seq;
    for(unsigned i=0;i<8;i++)
        req[8-i]="0123456789abcdef"[(tag>>(4*i))&15];
    req[9]=op;req[10]='0'+id/10;req[11]='0'+id%10;
    print_line(c,"Windows Wi-Fi / COM1");
    if(needs || op=='D') print_line(c,"Approve in the Windows helper within 25s.");
    uint64_t start=timer_ticks(),last=start;
    for(unsigned i=0;i<sizeof req;i++){
        while(!(inb(U+5)&32)){
            if(timer_ticks()-start>100){print_line(c,"COM1 TX timeout.");return;}
        }
        outb(U,req[i]);
    }
    static char buf[4096] __attribute__((section(".data")))={0};
    unsigned n=0;
    uint64_t limit=(needs || op=='D')?3600:1200;
    while(timer_ticks()-start<limit){
        uint8_t state=inb(U+5);
        if(state&30){print_line(c,"COM1 receive error. Retry.");return;}
        if(!(state&1)){
            if(timer_ticks()!=last){last=timer_ticks();net_poll();}
            __asm__ volatile("pause");
            continue;
        }
        uint8_t x=inb(U);
        if(n>=sizeof buf || (x!='\n' && (x<32 || x>126))){
            print_line(c,"Invalid host reply.");return;
        }
        buf[n++]=(char)x;
        if(n>=13 && x=='\n' && buf[n-2]=='.' && buf[n-3]=='\n'){
            bool ok=buf[9]=='\n';
            for(unsigned i=0;i<9;i++) if(buf[i]!=req[i]) ok=false;
            buf[n-2]=0;
            if(ok) vga_write(c,buf+10);
            else print_line(c,"Stale reply. Check host status.");
            return;
        }
    }
    print_line(c,"Host timeout. Check Windows before retrying.");
}
'''
bmi=r'''#pragma once
#include "firmware.h"
#include <stdbool.h>

typedef bool (*BmiWrite)(const uint8_t *,unsigned,void *);

static inline bool bmi_stream(AthBlob b,BmiWrite write,void *ctx)
{
    if(!b.p || !b.n || !write) return false;
    /* x86-64 little endian. Stream start, data, flush. */
    uint32_t msg[64]={13,0x1234};
    uint8_t *p=(uint8_t *)msg;
    if(!write(p,8,ctx)) return false;
    while(b.n){
        size_t n=b.n>248?248:b.n;
        if(n>=4) n&=~(size_t)3;
        unsigned len=n<4?4:(unsigned)n;
        msg[0]=14;msg[1]=len;
        for(unsigned i=0;i<len;i++) p[i+8]=i<n?b.p[i]:0;
        if(!write(p,len+8,ctx)) return false;
        b.p+=n;b.n-=n;
    }
    msg[0]=13;msg[1]=0;
    return write(p,8,ctx);
}
'''

example=r'''
#include <stdio.h>
#include "kernel/drivers/wifi/ath10k/ce.h"
#include "kernel/mm/pmm.h"
extern unsigned bmi_check(void);
/* Host fixture only. This does not check the actual kernel memory map. */
bool pmm_get_stats(struct pmm_stats *s){
    *s=(struct pmm_stats){.protected_end=0x40000000ull};
    return true;
}
int main(void){
    CeStats stats;
    AthBundle a;
    const char *err=ath9377_load(&a);
    if(!err) err=ce_test(&stats);
    if(err){puts(err);return 1;}
    size_t expect=4;
    size_t len[]={a.image.n,a.otp.n};
    for(unsigned i=0;i<2;i++)
        expect+=((len[i]&~(size_t)3)+247)/248+!!(len[i]%4);
    unsigned actual=bmi_check();
    printf("Image: %zu  OTP: %zu  Board: %zu\n",a.image.n,a.otp.n,a.board.n);
    printf("CE: %zu bytes / %zu descriptors / %zu wraps\n",stats.bytes,stats.descriptors,stats.wraps);
    printf("BMI: %u frames (expected %zu)\n",actual,expect);
    if(stats.bytes!=a.image.n+a.otp.n+a.board.n || actual!=expect)return 1;
    puts("PASS: CPU-only payload and boot-message checks. No radio access.");
    return 0;
}
'''
def test():
    with tempfile.TemporaryDirectory(prefix="build-wifi-test-",dir=".") as tmp:
        dest=Path(tmp)/"check"
        cmd=["gcc","-std=c11","-O2","-Wall","-Wextra","-Werror","-no-pie","-fno-pie","-I.",
             "kernel/drivers/wifi/ath10k/ce.c","kernel/drivers/wifi/ath10k/firmware.c",
             "-x","c","-","-o",str(dest)]
        subprocess.run(cmd,input=example,text=True,check=True)
        subprocess.run([str(dest.resolve())],check=True)
if sys.argv[1:]==["--test"]:
    test()
    raise SystemExit
if sys.argv[1:]: raise SystemExit("Run without options to install, or --test to check.")
p=Path("kernel/shell/net.inc")
h=Path("kernel/shell/ast.inc")
ce=Path("kernel/drivers/wifi/ath10k/ce.c")
s=p.read_text()
m=re.search(r'^static void net_cmd\s*\([^)]*\)\s*\{',s,re.M)
if not m or "ce_test" not in s or "wifi.inc" in s or "bmi_check" in ce.read_text():
    raise SystemExit("Expected unpatched 7.6.4")
code=r"""
#include "bmi.h"
struct BmiCheck { unsigned head,tail,frames; };
static bool bmi_loop(const uint8_t *p,unsigned n,void *ctx){
    struct BmiCheck *t=ctx;
    if(n<8 || n>256 || (n&3) || !put(&t->tail,t->head,p,n)) return false;
    Desc r=pool.ring[t->head];
    if(r.len!=n || r.flags || r.addr!=(uintptr_t)pool.data[t->head]) return false;
    for(unsigned i=0;i<n;i++) if(pool.data[t->head][i]!=p[i]) return false;
    t->head=advance(t->head);t->frames++;
    return true;
}
unsigned bmi_check(void){
    AthBundle a;
    struct BmiCheck t={0};
    if(ath9377_load(&a) || !bmi_stream(a.otp,bmi_loop,&t) ||
       !bmi_stream(a.image,bmi_loop,&t)) return 0;
    return t.head==t.tail?t.frames:0;
}
"""
cmd=r"""
    if(equal(arg,"wifi") && (equal(rest,"test") ||
       (rest[0]=='h' && rest[1]=='o' && rest[2]=='s' && rest[3]=='t' &&
        (!rest[4] || rest[4]==' ')))) {
        if(uid){print_line(c,"Root required.");return;}
        if(rest[0]=='h'){wifi_host(c,split(rest));return;}
        net_cmd(c,uid,"wifi","status");
        net_cmd(c,uid,"wifi","firmware");
        CeStats st;
        const char *err=ce_test(&st);
        if(err){print_line(c,err);return;}
        metric(c,"CE bytes: ",st.bytes);
        unsigned n=bmi_check();
        if(n) metric(c,"BMI frames (CPU loopback): ",n);
        else print_line(c,"BMI loopback failed.");
        net_cmd(c,uid,"net","mmio");
        net_poll();net_status(c);
        return;
    }
"""


updates={
    p:s[:m.start()]+'#include "wifi.inc"\nextern unsigned bmi_check(void);\n'+s[m.start():m.end()]+cmd+s[m.end():],
    h:h.read_text().replace("firmware|mmio|dma]","firmware|mmio|dma|test|host]"),
    ce:ce.read_text()+code,
    ce.with_name("bmi.h"):bmi,
    p.with_name("wifi.inc"):guest,
    Path("tools/wifi-host.c"):host,
}
for f in updates:
    if f not in (p,h,ce) and f.exists(): raise SystemExit(f"Will not overwrite {f}.")
for n in ("firmware-6.bin","board-2.bin"):
    if not (Path("firmware/ath10k/QCA9377/hw1.0")/n).is_file():
        raise SystemExit("Missing firmware. Run bash tools/get-qca9377.sh first.")
b=Path(tempfile.mkdtemp(prefix="build-backup-wifi-",dir="."))
print("Backup:",b,flush=True)
for f in [p,h,ce]:
    (b/f).parent.mkdir(parents=True,exist_ok=True)
    (b/f).write_bytes(f.read_bytes())
written=[]
try:
    for f,data in updates.items():
        f.parent.mkdir(parents=True,exist_ok=True)
        written.append(f)
        f.write_text(data)
    test()
except BaseException:
    for f in written:
        if (b/f).exists(): f.write_bytes((b/f).read_bytes())
        elif f.exists(): f.unlink()
    print("Rolled back source edits.")
    raise
print("Installed. Run the normal NullOS build. No Windows program was started.")

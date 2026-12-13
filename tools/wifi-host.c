#define _WIN32_WINNT 0x0601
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

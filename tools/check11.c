#include <stdio.h>
#include "kernel/security/slot11.h"
static uint8_t image[LIMIT11];
int main(void)
{
    uint8_t h[HEADER11];
    if(fread(h,1,sizeof h,stdin)!=sizeof h) return 1;
    const uint8_t *r=row11(h);
    if(!r){fputs("Invalid system catalog or mismatched kernel public key.\n",stderr);return 1;}
    unsigned size=be713(r+28);
    if(fread(image,1,size,stdin)!=size || fgetc(stdin)!=EOF || !kernel11(r,image)){
        fputs("Kernel ISO failed the loader checks.\n",stderr);return 1;
    }
    puts("[ OK ] Signed ISO passed disk loader verification.");
    return 0;
}

#include "release.h"
#include "release_key.h"
#include "crypto.h"

/* Only public-key verification. RSA-2048, exponent 65537, fixed PKCS#1
 * v1.5 SHA256 encoding. Not constant time; never use for private operations. */
typedef struct { uint32_t word[64]; } Big713;
static int compare713(const Big713 *a,const Big713 *b)
{
    for(int i=63;i>=0;i--)
        if(a->word[i]!=b->word[i]) return a->word[i]>b->word[i]?1:-1;
    return 0;
}
static void add713(Big713 *a,const Big713 *b,const Big713 *mod)
{
    uint64_t v=0;
    for(unsigned i=0;i<64;i++){
        v+=a->word[i];v+=b->word[i];
        a->word[i]=(uint32_t)v;v>>=32;
    }
    if(v || compare713(a,mod)>=0){
        uint64_t borrow=0;
        for(unsigned i=0;i<64;i++){
            uint64_t t=(uint64_t)a->word[i]-mod->word[i]-borrow;
            a->word[i]=(uint32_t)t;borrow=t>>63;
        }
    }
}
static void mul713(Big713 *a,const Big713 *b,const Big713 *mod)
{
    Big713 result={{0}};
    for(int i=2047;i>=0;i--){
        add713(&result,&result,mod);
        if((b->word[i/32]>>(i%32))&1u) add713(&result,a,mod);
    }
    *a=result;
}
static bool signed713(const uint8_t *data,unsigned len)
{
    Big713 key,sig;
    for(unsigned i=0;i<64;i++){
        key.word[63-i]=be713(modulus713+4*i);
        sig.word[63-i]=be713(data+len+4*i);
    }
    if(compare713(&sig,&key)>=0) return false;
    Big713 result=sig;
    for(unsigned i=0;i<16;i++) mul713(&result,&result,&key);
    mul713(&result,&sig,&key);
    static const uint8_t prefix[]={0x30,0x31,0x30,0x0d,6,9,0x60,0x86,0x48,1,0x65,3,4,2,1,5,0,4,32};
    uint8_t encoded[256]={0,1};
    for(unsigned i=2;i<204;i++) encoded[i]=255;
    for(unsigned i=0;i<sizeof prefix;i++) encoded[205+i]=prefix[i];
    sha713(data,len,encoded+224);
    for(unsigned i=0;i<64;i++)
        if(result.word[63-i]!=be713(encoded+4*i)) return false;
    return true;
}
bool feed_signature141(const uint8_t *data,unsigned n)
{
    return n>=264 && be713(data)==0x4e313431 && signed713(data,n-256);
}
static bool valid713(const uint8_t *r)
{
    bool ended=false;
    if(r[0]<'a' || r[0]>'z' || r[23] || !be713(r+24)) return false;
    for(unsigned i=0;i<24;i++){
        uint8_t c=r[i];
        if(!c){ended=true;continue;}
        if(ended || !((c>='a' && c<='z') || (c>='0' && c<='9') || c=='-')) return false;
    }
    unsigned size=be713(r+28);
    return size && size<=(crypto_equal(r,(const uint8_t *)"system",7)?134217728u:ITEM_MAX);
}
bool catalog_ok(const uint8_t *data,unsigned n)
{
    if(n<328 || n>CAT_MAX || (n-264)%64 || be713(data)!=0x4e554c37 ||
       !be713(data+4) || !signed713(data,n-256)) return false;
    for(unsigned i=8;i<n-256;i+=64){
        if(!valid713(data+i)) return false;
        for(unsigned j=8;j<i;j+=64) if(crypto_equal(data+i,data+j,24)) return false;
    }
    return true;
}
bool payload_ok(const uint8_t *row,const uint8_t *data,unsigned n)
{
    uint8_t digest[32];
    if(!n || n!=be713(row+28)) return false;
    sha713(data,n,digest);
    return crypto_equal(digest,row+32,32);
}

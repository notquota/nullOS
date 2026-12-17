"""Generate static BearSSL anchors from the build machine's CA bundle."""
from pathlib import Path
import base64,json,os,re,sys,ssl
from urllib.parse import urlsplit

def tlvs(b):
    out=[]
    while b:
        n=b[1];i=2
        if n>=128:
            i+=n-128
            if i<3 or i>6:raise ValueError("Invalid DER")
            n=int.from_bytes(b[2:i],'big')
        if n+i>len(b): raise ValueError('Short DER')
        out.append((b[0],b[:i+n],b[i:i+n]))
        b=b[i+n:]
    return out

def blob(b):
    return '(unsigned char*)"'+''.join('\\x%02x'%i for i in b)+'",'+str(len(b))
def anchor(der):
    t=tlvs(tlvs(tlvs(der)[0][2])[0][2])
    if t[0][0]==160:t=t[1:]
    dn=t[4][1]
    alg,key=tlvs(t[5][2]);oids=tlvs(alg[2])
    oid=oids[0][2].hex()
    bits=key[2][1:]
    if oid=='2a864886f70d010101':
        n,e=[p[2].lstrip(b'\0') for p in tlvs(tlvs(bits)[0][2])]
        if len(n)<256:return None
        k='BR_KEYTYPE_RSA,{.rsa={'+blob(n)+','+blob(e)+'}}'
    elif oid=='2a8648ce3d0201':
        curve={'2a8648ce3d030107':23,'2b81040022':24,'2b81040023':25}.get(oids[1][2].hex())
        if not curve:return None
        k='BR_KEYTYPE_EC,{.ec={'+str(curve)+','+blob(bits)+'}}'
    else:return None
    return '{{'+blob(dn)+'},BR_X509_TA_CA,{'+k+'}}'
def generate(out,ca,origins):
    certs=re.findall(rb'-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----',Path(ca).read_bytes(),re.S)
    roots=[a for c in certs if (a:=anchor(base64.b64decode(c)))]
    if not roots or not 1<=len(origins)<=2:raise ValueError('Need trusted CAs and 1-2 HTTPS sources')
    hosts=[];dirs=[]
    for url in origins:
        u=urlsplit(url)
        if not (u.hostname and re.fullmatch('[a-z0-9.-]{1,120}',u.netloc) and u.hostname==u.netloc
                and re.fullmatch('/[A-Za-z0-9._/-]{0,170}',u.path) and '..' not in u.path and u.path.endswith('/')
                and url=='https://'+u.hostname+u.path):raise ValueError('Require https://host/path/ : '+url)
        hosts.append(u.hostname);dirs.append(u.path)
    def arr(name,a):return 'static const char *const '+name+'[]={'+','.join(map(json.dumps,a))+'};\n'
    (out/'anchors12.h').write_text('static const br_x509_trust_anchor roots12[]={\n'+',\n'.join(roots)+'};\n'+arr('hosts12',hosts)+arr('dirs12',dirs))
    print('[ TLS ]',len(roots),'CA roots; repositories:',*origins)
if __name__=='__main__':
    generate(Path(sys.argv[1]),os.getenv('NULLOS_CA_FILE') or '/etc/ssl/certs/ca-certificates.crt',
             json.loads(Path(__file__).with_name('origin12.json').read_text()))

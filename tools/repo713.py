#!/usr/bin/env python3
"""NullOS 7.13. Run this trusted copy, NOT one obtained from the repository being checked.
No args: serve the signed development catalog on Windows loopback.
serve --origin https://host/path [--mirror https://host/path]  online
serve --local DIR                                          offline
publish SERIAL INPUT_DIRECTORY OUTPUT_DIRECTORY [--iso FILE]  on signing machine
stage SERIAL SHA256 --origin https://host/path               download verified ISO
stage SERIAL SHA256 --local DIR                             test local ISO
"""
import argparse, base64, hashlib, http.client, re, socketserver, ssl, struct, subprocess
from pathlib import Path
from urllib.parse import urlsplit

MODULUS=int("a599dbc8eda9596930527f5d83fd46061d7e6a973482b8958d6425ab4f39479a4758b9708b1e3ac1ca71f8d5173a102cb390b7f81173eda2200fb8127824872e9e8ba61665922c833eccee21ffaff966e27bc5c69619ab4e0f7339c6fdd4bb70a9f725268c20d1fcf987ac02ec44bdeda0556dad13afbc2ac1a39a45db03860a0243847ed440ed2f6ea6ec93f1d91cd078f0111297e04692d33e05fa34403f3a2b7e2044b957fdfa3f1e1042907d186866f717ab260b6dc1827d2158dd6abf6d8a8420e11d8c29745d012441de7d9620c7a63e7434658c62d1e47e4e18fa19ba24f04c75c8d2c7f16d0b7774a2d08d2a978f50088d77431fa8c0d950d3421b83",16)
DEMO=base64.b64decode("TlVMNwAAAAFoZWxsbwAAAAAAAAAAAAAAAAAAAAAAAAAAAAABAAAALpiFUDfEVTtpG4dkw2Iozf1m8M5KMSJkHiSwNNA2RPH4F+tEnVqvJzvNtn42UEmCBR+WjcnxvmsEww88kJFls5i0gje+Zu5dDbzAj1020RjFev0dOk0EiQRrzDERNXuHIkRzgSpGB/1JV6QeaN6kCGCIDAuMi2+Mai1BP3NO+mF1bgn8RaYK0soadj9bZezzR+3Z8nLC36fCcJPK5XfT3jd1EnTxD/JcihiHyrQEGw1b57dz6RcOzpPdcNSB7iwVjDj2FoUiAM3TFPZpxhDqX1nVO1z/zmm3SglcI5XqH/HoT51eW590w2166Jq9hjzaZWn2dlOBd3a+Xt0ig9O7NLrCoeaoArEgvbDLvU+KI9xYm4zyVGTudBR4TGbaOlAizw==")
HELLO=b"Hello from the signed NullOS 7.13 repository!\n"
KEY=Path.home()/".config"/"nullos"/"release713.pem"
LOCAL_ISO=None
PORT=4713
MAX=262144
EXTRA8={}
ISO_MAX=128*1024*1024
ROW=struct.Struct(">24sII32s")
def require(ok,reason):
    if not ok: raise ValueError(reason)
def sha(data): return hashlib.sha256(data).digest()
def name_ok(name):
    return bool(re.fullmatch("[a-z][a-z0-9-]{0,22}",name))
def parse(blob):
    require(328<=len(blob)<=1288 and len(blob)%64==8 and blob[:4]==b"NUL7","invalid catalog")
    msg=blob[:-256]
    sig=int.from_bytes(blob[-256:],"big")
    require(sig<MODULUS,"invalid signature range")
    prefix=bytes.fromhex("3031300d060960864801650304020105000420")
    expected=b"\0\1"+b"\xff"*202+b"\0"+prefix+sha(msg)
    require(pow(sig,65537,MODULUS).to_bytes(256,"big")==expected,"signature mismatch")
    serial=int.from_bytes(msg[4:8],"big")
    require(serial,"serial zero")
    result={}
    for raw,v,size,digest in ROW.iter_unpack(msg[8:]):
        name=raw.rstrip(b"\0").decode("ascii")
        require(name_ok(name) and name not in result and v,"bad record")
        require(0<size<=(ISO_MAX if name=="system" else MAX),"bad length")
        result[name]=(v,size,digest)
    return serial,result

def publish(a):
    require(0<a.serial<2**32 and a.input.is_dir(),"supply positive serial and data directory")
    require(not a.output.exists(),"publish to a NEW directory")
    items={}
    for f in sorted(a.input.iterdir()):
        require(name_ok(f.name) and f.name!="system" and not f.is_symlink()
                and f.is_file() and 0<f.stat().st_size<=MAX,"bad package: "+f.name)
        items[f.name]=f.read_bytes()
    if a.iso:
        require(a.iso.is_file() and a.iso.stat().st_size<=ISO_MAX,"bad ISO size")
        data=a.iso.read_bytes()
        require(data[32769:32774]==b"CD001","not an ISO9660 image")
        items["system"]=data
    require(1<=len(items)<=16,"1 to 16 items including system")
    msg=b"NUL7"+struct.pack(">I",a.serial)
    for name,data in items.items():
        msg+=ROW.pack(name.encode(),a.serial,len(data),sha(data))
    require(KEY.is_file(),"signing key missing: "+str(KEY))
    sig=subprocess.check_output(["openssl","dgst","-sha256","-sign",str(KEY)],input=msg)
    parse(msg+sig)
    a.output.mkdir(parents=True)
    for name,data in items.items():
        (a.output/(name+".bin")).write_bytes(data)
    (a.output/"index.bin").write_bytes(msg+sig)
    print("Signed release",a.serial,"at",a.output)
    if a.iso: print("ISO SHA256",sha(items["system"]).hex())

def https(base,leaf,cap,head=False,context=None):
    u=urlsplit(base)
    require(u.scheme=="https" and u.hostname and u.username is None and
            not u.query and not u.fragment,"use an HTTPS base URL without credentials or query")
    ctx=context or ssl.create_default_context()
    require(ctx.verify_mode==ssl.CERT_REQUIRED and ctx.check_hostname,"TLS verification required")
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    conn=http.client.HTTPSConnection(u.hostname,u.port or 443,timeout=6,context=ctx)
    try:
        conn.request("HEAD" if head else "GET",u.path.rstrip("/")+"/"+leaf,
                     headers={"Connection":"close","User-Agent":"NullOS-Relay/7.13"})
        r=conn.getresponse()
        if head: return b"TLS"
        require(r.status==200,"HTTP "+str(r.status)+" (redirects disabled)")
        require(r.length is None or 0<=r.length<=cap,"response too large")
        data=r.read(cap+1)
        require(len(data)<=cap,"response too large")
        return data
    finally: conn.close()

class Repo:
    def __init__(self,a):
        self.local=a.local
        self.origin=a.origin
        require(not a.mirror or a.origin,"--mirror requires --origin")
        self.urls=[u for u in (a.origin,a.mirror) if u]
        self.index=self.read("index.bin",1288)
        self.serial,self.rows=parse(self.index)
    def read(self,leaf,cap):
        if self.local:
            p=self.local/leaf
            require(not p.is_symlink() and p.is_file() and p.stat().st_size<=cap,"bad local artifact")
            with p.open("rb") as f: data=f.read(cap+1)
            require(len(data)<=cap,"too large")
            return data
        if not self.urls:
            if leaf=="system.bin" and LOCAL_ISO:
                local=Path(__file__).resolve().parent/LOCAL_ISO
                require(not local.is_symlink() and local.stat().st_size==cap,"wrong ISO size")
                with local.open("rb") as f: return f.read(cap+1)
            if leaf in EXTRA8: return base64.b64decode(EXTRA8[leaf],validate=True)
            return {"index.bin":DEMO,"hello.bin":HELLO}[leaf]
        for i,url in enumerate(self.urls):
            try: return https(url,leaf,cap)
            except (ssl.SSLError,ValueError): raise
            except (OSError,http.client.HTTPException):
                if i+1==len(self.urls): raise
                print("Origin unavailable, trying configured HTTPS mirror")
    def get(self,name):
        _,size,digest=self.rows[name]
        data=self.read(name+".bin",size)
        require(len(data)==size and sha(data)==digest,"payload mismatch")
        return data
    def serve(self,q):
        if q.startswith(b"B "):
            match=re.fullmatch(rb"B ([a-z][a-z0-9-]{0,22}) ([0-9]{1,3})",q)
            require(match is not None,"bad block request")
            name=match[1].decode("ascii")
            require(name in self.rows and name!="system" and int(match[2])<272,"unknown block")
            return self.read(f"{name}.{int(match[2])}.blk",32737)
        if q==b"INDEX": return self.index
        if q==b"PING": return b"PONG"
        if q==b"TLS": return https(self.origin or "https://example.com","",0,True)
        require(q.startswith(b"GET "),"unknown request")
        name=q[4:].decode("ascii")
        require(name in self.rows and name!="system","not a data package")
        return self.get(name)

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(8)
        try:
            line=self.rfile.readline(64)
            require(line.endswith(b"\n"),"bad request")
            data=self.server.repo.serve(line[:-1])
        except (ValueError,OSError,KeyError,http.client.HTTPException) as e:
            print("Denied:",e,flush=True)
            data=b""
        try: self.request.sendall(struct.pack(">I",len(data))+data)
        except OSError: pass

class Server(socketserver.TCPServer):
    def __init__(self,repo,port=PORT):
        self.repo=repo
        super().__init__(("127.0.0.1",port),Handler)

def stage(repo,serial,digest):
    require(serial==repo.serial and "system" in repo.rows,"wrong release or missing ISO")
    require(digest.lower()==repo.rows["system"][2].hex(),"wrong ISO digest")
    data=repo.get("system")
    require(data[32769:32774]==b"CD001","not ISO9660")
    path=Path("NullOS-"+str(serial)+".iso")
    with path.open("xb") as f:
        try:
            f.write(data)
            f.flush()
        except BaseException:
            f.close()
            path.unlink()
            raise
    print("Verified and staged:",path.resolve(),sha(data).hex())

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=p.add_subparsers(dest="command")
    pub=sub.add_parser("publish")
    pub.add_argument("serial",type=int)
    pub.add_argument("input",type=Path)
    pub.add_argument("output",type=Path)
    pub.add_argument("--iso",type=Path)
    for cmd in ("serve","stage"):
        z=sub.add_parser(cmd)
        if cmd=="stage":
            z.add_argument("serial",type=int)
            z.add_argument("digest")
        group=z.add_mutually_exclusive_group()
        group.add_argument("--local",type=Path)
        group.add_argument("--origin")
        z.add_argument("--mirror")
    a=p.parse_args()
    if not a.command: a=p.parse_args(["serve"])
    if a.command=="publish": return publish(a)
    repo=Repo(a)
    if a.command=="stage": return stage(repo,a.serial,a.digest)
    print("Catalog",repo.serial,"verified. Restart helper to refresh. Ctrl+C to stop.")
    with Server(repo) as server:
        print("NullOS: 127.0.0.1:"+str(PORT),flush=True)
        server.serve_forever()
if __name__=="__main__":
    try: main()
    except KeyboardInterrupt: pass
    except (OSError,ValueError,KeyError,http.client.HTTPException) as e:
        raise SystemExit("Repo: "+str(e))

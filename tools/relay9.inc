# Chapter 9 extension, included verbatim in the signed-catalog helper.
import os, shutil, tempfile, threading, secrets, time

def git9(root,*args,cap=65536):
    # Private bare repository; no checkout, hooks, aliases or credentials.
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1',GIT_TERMINAL_PROMPT='0',
               GIT_NO_REPLACE_OBJECTS='1')
    cmd=['git','--no-pager','-c','core.hooksPath='+os.devnull,
         '-c','http.sslVerify=true','-c','http.followRedirects=false',
         '-c','protocol.allow=never','-c','protocol.https.allow=always',
         '-c','protocol.file.allow=always','-c','fetch.fsckObjects=true',*args]
    result=subprocess.run(cmd,cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,timeout=40)
    require(result.returncode==0 and len(result.stdout)<=cap,'git failed or response too large')
    return result.stdout

def checkpackages9(read,index):
    serial,rows=parse(index)
    for name,(_,size,digest) in rows.items():
        if name=='system':continue
        m=read(name+'.bin',size)
        require(len(m)==size and sha(m)==digest,'package digest mismatch')
        if not m.startswith(b'NPKG\0\0\0\2'):continue
        require(len(m)>=44,'bad manifest')
        count,deps=struct.unpack_from('>II',m,36)
        require(1<=count<=16 and deps<=8,'bad file count')
        pos=44+28*deps;block=0;total=0
        for i in range(count):
            require(pos+52<=len(m),'short manifest')
            left=int.from_bytes(m[pos+48:pos+52],'big');pos+=52;total+=left
            require(total<=8388608,'package exceeds limit')
            while left:
                n=min(32736,left);left-=n
                data=read(f'{name}.{block}.blk',32737);block+=1
                require(data and data[0] in (0,1),'bad block')
                if data[0]==0: raw=data[1:]
                else:
                    raw=bytearray();off=1
                    while off<len(data):
                        tag=data[off];off+=1
                        size=(tag&127)+1
                        if tag&128:
                            require(off<len(data),'bad run')
                            raw+=data[off:off+1]*size;off+=1
                        else:
                            require(off+size<=len(data),'bad literal')
                            raw+=data[off:off+size];off+=size
                        require(len(raw)<=n,'bad expansion')
                require(len(raw)==n and sha(raw)==m[pos:pos+32],'block mismatch')
                pos+=32
        require(pos==len(m),'extra manifest bytes')
    return serial,rows

class Git9:
    def __init__(self,source,base,branch='main'):
        self.repo=base;self.state='ready';self.source=source;self.lock=threading.Lock()
        self.tmp=tempfile.TemporaryDirectory(prefix='nullos9-')
        self.path=Path(self.tmp.name);self.head=None
        require(re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,62}',branch),'simple branch required')
        self.branch='refs/heads/'+branch
        git9(self.path,'init','--bare','--quiet','--template=')
        self.update()
    def git(self,*args,**kw):return git9(self.path,*args,**kw)
    def update(self):
        self.git('fetch','--no-tags','--no-recurse-submodules','--',self.source,self.branch)
        head=self.git('rev-parse','--verify','FETCH_HEAD^{commit}').strip().decode('ascii')
        require(re.fullmatch('[0-9a-f]{40}',head),'expected SHA1 Git repository')
        cache={}
        def take(leaf,cap):
            ref=head+':'+leaf
            size=int(self.git('cat-file','-s',ref))
            require(0<size<=cap,'invalid artifact size')
            data=self.git('cat-file','blob',ref,cap=cap)
            require(len(data)==size,'truncated blob')
            cache[leaf]=data;return data
        index=take('index.bin',1288)
        serial,rows=checkpackages9(take,index)
        with self.lock:
            old=self.repo
            require(serial>old.serial or (serial==old.serial and index==old.index),'older or conflicting release')
            if self.head and serial==old.serial:
                require(self.head==head,'new Git commit must increment serial')
            new=object.__new__(Repo)
            new.serial,new.rows,new.index,new.origin=serial,rows,index,None
            new.read=lambda leaf,cap:cache[leaf]
            self.repo=new;self.head=head;self.state='ready'
    def background(self):
        try:self.update()
        except Exception as e:
            print('Fetch failed:',str(e),flush=True)
            with self.lock:self.state='fetch failed; previous release retained'
    def serve(self,q):
        with self.lock:
            repo,head=self.repo,self.head
            if q==b'G FETCH':
                if self.state!='fetching':
                    self.state='fetching';threading.Thread(target=self.background,daemon=True).start()
                return b'Fetch started. Check git status before ast update.'
            if q==b'G STATUS':return f'{self.state} | signed catalog {repo.serial} | {head[:12]}'.encode()
        if q==b'G HEAD':return head.encode()
        if q==b'G LOG':return self.git('log','--no-show-signature','-8','--format=%h %s',head)[:1800]
        if q==b'G FILES':return self.git('ls-tree','-r','--name-only',head)[:1800]
        if q==b'G VERSION':return self.git('version')
        return repo.serve(q)

class Nano9:
    # One session only. No paths, arguments or commands from the VM.
    def __init__(self,repo):
        self.repo=repo;self.buf=bytearray();self.phase='new';self.code=secrets.token_hex(8).encode()
        self.deadline=time.monotonic()+600
        self.exe=shutil.which('nano')
        if not self.exe and os.name=='nt':
            p=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Git/usr/bin/nano.exe'
            if p.is_file():self.exe=str(p)
        require(self.exe and b'GNU nano' in subprocess.check_output([self.exe,'--version'],timeout=4),
                'GNU nano required on host PATH (or Git for Windows usr/bin)')
        print('One-time gnano code (10 min):',self.code.decode(),flush=True)
    def edit(self):
        try:
            if input('Edit one VM text copy in GNU nano? Type YES: ')!='YES':
                raise ValueError('not approved')
            with tempfile.TemporaryDirectory(prefix='nullos-edit-') as d:
                p=Path(d)/'note.txt';p.write_bytes(self.buf)
                subprocess.run([self.exe,'-I','-R','-L','note.txt'],cwd=d,check=True,timeout=480)
                require(not p.is_symlink() and p.is_file() and p.stat().st_size<=8192,'invalid edit')
                data=p.read_bytes()
                require(all(c in (9,10) or 32<=c<=126 for c in data),'ASCII/LF text only')
                self.buf=data;self.phase='done'
        except Exception as e:
            print('Edit cancelled:',e,flush=True);self.phase='abort'
    def serve(self,q):
        if not q.startswith(b'N '):return self.repo.serve(q)
        _,code,op=q.split(b' ',2)
        require(time.monotonic()<=self.deadline and secrets.compare_digest(code,self.code),'pairing failed')
        if op==b'START' and self.phase=='new':
            self.phase='upload';return b'OK'
        if op.startswith(b'D ') and self.phase=='upload':
            data=bytes.fromhex(op[2:].decode('ascii'))
            require(len(data)+len(self.buf)<=8192 and all(x in (9,10) or 32<=x<=126 for x in data),'invalid text')
            self.buf+=data;return b'OK'
        if op==b'EDIT' and self.phase=='upload':
            self.phase='editing';threading.Thread(target=self.edit,daemon=True).start();return b'OK'
        if op==b'READ':
            if self.phase=='editing':return b'WAIT'
            if self.phase=='abort':return b'CANCEL'
            if self.phase=='done':
                reply=b'='+self.buf;self.buf=b'';self.phase='closed';return reply
        raise ValueError('invalid editor request')

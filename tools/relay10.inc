# Only NEW ISO copies. No guest paths, commands, mounts or replacement.
class Update10:
    def __init__(self,repo,a):
        self.repo=repo;self.a=a;self.home=Path(__file__).resolve().parent
        self.stage=self.home/'NullOS-staged'
        self.state=b'R';self.lock=threading.Lock()
        self.reset()
    def reset(self):
        if getattr(self,'tmp',None):
            self.tmp.close()
            Path(self.tmp.name).unlink(missing_ok=True)
        self.tmp=self.data=self.plan=None;self.pos=0
    def current(self):
        if isinstance(self.repo,Git9):
            with self.repo.lock:return self.repo.repo,self.repo.head
        return self.repo,None
    def refresh(self):
        try:
            fresh=Repo(self.a)
            checkpackages9(fresh.read,fresh.index)
            with self.lock:
                require(fresh.serial>self.repo.serial or fresh.index==self.repo.index,'older or conflicting release')
                self.repo=fresh;self.state=b'R'
        except Exception as e:
            print('Refresh failed:',e,flush=True)
            with self.lock:self.state=b'E'
    def status(self):
        if isinstance(self.repo,Git9):
            with self.repo.lock:s=self.repo.state
            return b'R' if s=='ready' else b'W' if s=='fetching' else b'E'
        with self.lock:return self.state
    def start(self):
        self.reset()
        if isinstance(self.repo,Git9):self.repo.serve(b'G FETCH')
        elif self.a.origin or self.a.local:
            with self.lock:
                if self.state!=b'W':
                    self.state=b'W'
                    threading.Thread(target=self.refresh,daemon=True).start()
        return self.status()
    @staticmethod
    def match(p,n,d):
        if p.is_symlink() or not p.is_file() or p.stat().st_size!=n:return False
        h=hashlib.sha256()
        with p.open('rb') as f:
            for block in iter(lambda:f.read(262144),b''):h.update(block)
        return h.digest()==d
    def check(self,serial):
        self.reset()
        repo,head=self.current()
        require(repo.serial==serial and self.status()==b'R','release changed')
        _,size,digest=repo.rows['system']
        require(32774<=size<=ISO_MAX,'bad ISO size')
        if LOCAL_ISO and self.match(self.home/LOCAL_ISO,size,digest):return b'C'
        require(not self.stage.is_symlink(),'staging link')
        dest=self.stage/(digest.hex()+'.iso')
        if self.match(dest,size,digest):return b'S'
        require(not dest.exists() and not dest.is_symlink(),'existing ISO mismatch')
        self.plan=(repo,head,dest,size,digest)
        return b'P'
    def step(self,serial):
        require(self.plan is not None,'no plan')
        repo,head,dest,size,digest=self.plan
        require(repo.serial==serial and self.current()==(repo,head),'release changed')
        if self.data is None:
            if head:
                ref=head+':system.bin'
                require(int(self.repo.git('cat-file','-s',ref))==size,'wrong Git ISO size')
                data=self.repo.git('cat-file','blob',ref,cap=size)
            else:data=repo.get('system')
            require(len(data)==size and data[32769:32774]==b'CD001' and sha(data)==digest,'bad ISO')
            self.stage.mkdir(mode=0o700,exist_ok=True)
            require(not self.stage.is_symlink(),'unsafe directory')
            self.tmp=tempfile.NamedTemporaryFile(dir=self.stage,suffix='.part',delete=False)
            self.data=data
        block=self.data[self.pos:self.pos+262144]
        require(self.tmp.write(block)==len(block),'short write')
        self.pos+=len(block)
        if self.pos<size:return bytes([100*self.pos//size])
        self.tmp.flush();os.fsync(self.tmp.fileno());self.tmp.close()
        path=Path(self.tmp.name)
        require(self.match(path,size,digest),'readback failed')
        os.link(path,dest) # exclusive, no collision with mounted ISO
        self.reset()
        print('Verified host ISO staged:',dest,flush=True)
        return bytes([100])
    def chunk11(self,serial,i):
        repo,head=self.current()
        require(repo.serial==serial and self.status()==b'R','release changed')
        _,size,digest=repo.rows['system']
        offset=i*65536
        require(0<=offset<size<=24*1024*1024-1536,'bad block or ISO too large')
        if getattr(self,'cached11',None)!=(repo,head,digest):
            if head:
                ref=head+':system.bin'
                require(int(self.repo.git('cat-file','-s',ref))==size,'wrong Git ISO size')
                data=self.repo.git('cat-file','blob',ref,cap=size)
            else:data=repo.get('system')
            require(len(data)==size and sha(data)==digest,'corrupt ISO')
            self.image11=data;self.cached11=(repo,head,digest)
        return self.image11[offset:offset+65536]
    def serve(self,q):
        if not q.startswith(b'U '):return self.repo.serve(q)
        try:
            part=re.fullmatch(rb'U KERNEL ([0-9]{1,10}) ([0-9]{1,3})',q)
            if part:return self.chunk11(int(part[1]),int(part[2]))
            if q==b'U START':return self.start()
            if q==b'U STATE':return self.status()
            if q==b'U SOURCE':
                a=self.a
                label=a.git_url or ('NullPackages.bundle' if a.git_bundle else
                    a.origin or ('local repository' if a.local else 'embedded catalog'))
                return label.removesuffix('.git').encode('ascii','replace')[:160]
            if q==b'U CANCEL':self.reset();return b'K'
            m=re.fullmatch(rb'U (CHECK|ISO) ([0-9]{1,10})',q)
            require(m is not None,'unknown operation')
            return (self.check if m[1]==b'CHECK' else self.step)(int(m[2]))
        except Exception as e:
            self.reset();print('Update denied:',e,flush=True);return b''

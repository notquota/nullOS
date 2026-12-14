#!/usr/bin/env python3
"""Verify a local release. Only --push publishes the verified release tree.
Does not use the developer index, switch branches or force a ref."""
from pathlib import Path
import argparse,runpy,subprocess as sp,tempfile
import repo713 as repo
from publish10 import extend

BRANCH='refs/heads/nullos-releases'
URL='https://github.com/notquota/nullOS.git'

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("bundle",type=Path)
    p.add_argument("--push",action="store_true",help="publish to the public nullos-releases branch")
    a=p.parse_args()
    bundle=a.bundle.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='nullos-branch-') as work:
        root=Path(work)
        def git(*args,timeout=150):
            return sp.check_output(['git','--no-pager','-c','fetch.fsckObjects=true',*args],cwd=root,timeout=timeout)
        git('init','--bare','--quiet','--template=')
        git('fetch','--quiet','--no-tags','--no-recurse-submodules','--',str(bundle),'refs/heads/main')
        commit=git('rev-parse','FETCH_HEAD^{commit}').strip().decode()
        tree=git('rev-parse',commit+'^{tree}').strip().decode()
        paths={}
        for row in git('ls-tree','-z',tree).split(b'\0'):
            if not row:continue
            meta,leaf=row.split(b'\t',1)
            repo.require(meta.startswith(b'100644 blob ') or meta.startswith(b'100755 blob '),'only regular files')
            paths[leaf.decode('ascii')]=meta.split()[2].decode()
        def read(leaf,cap):
            oid=paths.pop(leaf)
            repo.require(int(git('cat-file','-s',oid))<=cap,'artifact too large')
            return git('cat-file','blob',oid)
        check=root/'check.py'
        check.write_text(extend(Path(repo.__file__).read_text()))
        h=runpy.run_path(str(check))
        serial,rows=h['checkpackages9'](read,read('index.bin',1288))
        _,size,digest=rows['system'];image=read('system.bin',size)
        repo.require(len(image)==size and image[32769:32774]==b'CD001' and repo.sha(image)==digest,'bad system image')
        repo.require(not paths,'unexpected extra files')
        print('Verified release',serial,'for',URL,BRANCH)
        print('Catalog:',', '.join(rows),'| ISO bytes:',size)
        if not a.push:
            print('Local verification only. Nothing published.');return
        refs=git('ls-remote','--refs',URL,BRANCH).splitlines()
        parent=[]
        if refs:
            git('fetch','--quiet','--no-tags','--',URL,BRANCH)
            prev=git('rev-parse','FETCH_HEAD^{commit}').strip().decode()
            prior=git('cat-file','blob',prev+':index.bin')
            old,_=repo.parse(prior)
            repo.require(serial>old,'use a higher catalog serial')
            parent=['-p',prev]
        tip=git('-c','user.name=NullOS','-c','user.email=release@nullos.invalid',
                'commit-tree',tree,*parent,'-m',f'NullOS signed release {serial}').strip().decode()
        sp.run(['git','push',URL,tip+':'+BRANCH],check=True,cwd=root,timeout=180)
if __name__=='__main__':main()

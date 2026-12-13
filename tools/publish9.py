#!/usr/bin/env python3
"""Package the *local trusted* build, then export a data-only Git bundle and HTTPS directory."""
import argparse,base64,sys,subprocess,tempfile,runpy
from pathlib import Path
import npkg

def extend(src):
    def swap(a,b):
        nonlocal src
        if src.count(a)!=1:raise ValueError('unexpected 7.13 relay source: '+a)
        src=src.replace(a,b)
    swap('class Handler(',Path(__file__).with_name('relay9.inc').read_text()+'\nclass Handler(')
    swap('self.rfile.readline(64)','self.rfile.readline(512)')
    swap('        group.add_argument("--origin")','''        group.add_argument("--origin")
        if cmd=="serve":
            group.add_argument("--git-bundle",type=Path)
            group.add_argument("--git-url")
            z.add_argument("--branch",default="main")
            z.add_argument("--nano",action="store_true")''')
    swap('    print("Catalog",repo.serial,"verified. Restart helper to refresh. Ctrl+C to stop.")','''    if a.git_bundle or a.git_url:
        if a.git_bundle:
            require(a.git_bundle.is_file() and not a.git_bundle.is_symlink(),"expected local .bundle")
            src=str(a.git_bundle.resolve())
        else:
            src=a.git_url
            require(re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]+)?/[A-Za-z0-9_./-]+",src),"use a trusted HTTPS Git URL without credentials")
        repo=Git9(src,repo,a.branch)
        print("Git release",repo.head,"signed catalog",repo.repo.serial)
    else: print("Catalog",repo.serial,"verified. Restart for HTTPS refresh.")
    if a.nano:repo=Nano9(repo)''')
    compile(src,'NullRepo','exec')
    return src

def export(helper,out):
    # Only invoked with the just-generated local Python helper, never downloaded code.
    h=runpy.run_path(str(helper))
    repo=h['Repo'](argparse.Namespace(local=None,origin=None,mirror=None))
    h['checkpackages9'](repo.read,repo.index)
    directory=out/'https'
    directory.mkdir()
    (directory/'index.bin').write_bytes(repo.index)
    (directory/'hello.bin').write_bytes(h['HELLO'])
    for name,encoded in h['EXTRA8'].items():
        if Path(name).name!=name:raise ValueError('invalid package file')
        (directory/name).write_bytes(base64.b64decode(encoded,validate=True))
    bundle=out/'NullPackages.bundle'
    with tempfile.TemporaryDirectory() as work:
        git=lambda *args:h['git9'](work,*args)
        git('init','--quiet','--template=','-b','main')
        for f in directory.iterdir():(Path(work)/f.name).write_bytes(f.read_bytes())
        git('add','--','.')
        git('-c','user.name=NullOS','-c','user.email=release@nullos.invalid',
            'commit','-q','-m','NullOS packages '+str(repo.serial))
        git('bundle','create',str(bundle.resolve()),'refs/heads/main')
    print('Data-only Git bundle:',bundle)
    print('For HTTPS hosting, publish the contents of',directory,'(packages only).')

def main(args):
    serial=int(args[0]);iso=Path(args[1])
    npkg.bundle(serial,iso,[Path(p) for p in args[2:]])
    helper=iso.parent/('NullRepo-'+str(serial)+'.py')
    helper.write_text(extend(helper.read_text()))
    export(helper,iso.parent)
if __name__=='__main__':main(sys.argv[1:])

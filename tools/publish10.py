#!/usr/bin/env python3
"""Package the *local trusted* build, then export a data-only Git bundle and HTTPS directory."""
import argparse,base64,sys,subprocess,tempfile,runpy
from pathlib import Path
import npkg

import publish9
def extend(src):
    text=publish9.extend(src)
    mark='    if a.nano:repo=Nano9(repo)'
    if text.count(mark)!=1:raise ValueError('unexpected Chapter 9 helper')
    text=text.replace(mark,'    repo=Update10(repo,a)\n'+mark)
    inc=Path(__file__).with_name('relay10.inc').read_text()
    text=text.replace('class Handler(',inc+'\nclass Handler(')
    compile(text,'NullRepo','exec')
    return text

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
    (directory/'system.bin').write_bytes(repo.get('system'))
    bundle=out/'NullPackages.bundle'
    with tempfile.TemporaryDirectory() as work:
        git=lambda *args:h['git9'](work,*args)
        git('init','--quiet','--template=','-b','main')
        for f in directory.iterdir():(Path(work)/f.name).write_bytes(f.read_bytes())
        git('add','-f','--','.')
        git('-c','user.name=NullOS','-c','user.email=release@nullos.invalid',
            'commit','-q','-m','NullOS packages '+str(repo.serial))
        git('bundle','create',str(bundle.resolve()),'refs/heads/main')
    print('Data-only Git bundle:',bundle)
    print('For HTTPS hosting, publish the contents of',directory,'(packages and ISO).')

def main(args):
    serial=int(args[0]);iso=Path(args[1])
    npkg.bundle(serial,iso,[Path(p) for p in args[2:]])
    helper=iso.parent/('NullRepo-'+str(serial)+'.py')
    helper.write_text(extend(helper.read_text()))
    export(helper,iso.parent)
if __name__=='__main__':main(sys.argv[1:])

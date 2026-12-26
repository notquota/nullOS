"""Write the catalog and data blocks for feed141, with no generated Python server."""
import os,shutil,struct,subprocess as sp,sys,tempfile
from pathlib import Path
import npkg
from npkg import repo,need

def snapshot(root,serial):
    # Only release payload files enter the temporary Git tree.
    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1',
               GIT_AUTHOR_DATE='2000-01-01T00:00:00Z',GIT_COMMITTER_DATE='2000-01-01T00:00:00Z')
    with tempfile.TemporaryDirectory() as temp:
        def git(*args):
            return sp.check_output(['git','-c','core.hooksPath='+os.devnull,
                '-c','user.name=NullOS','-c','user.email=release@nullos.invalid',
                *args],cwd=temp,env=env,timeout=90)
        git('init','-q','--template=','-b','main')
        for file in sorted(root.iterdir()):
            shutil.copyfile(file,Path(temp)/file.name)
        git('add','-f','--','.')
        git('commit','-qm','NullOS release '+str(serial))
        return npkg.pack2('gitrefs',serial,{'HEAD':git('rev-parse','HEAD'),
            'files':git('ls-files'),'log':git('log','-1','--format=%h %s')},{})

def publish(serial,iso,packages,envelope=False):
    need(0<serial<2**32 and repo.KEY.is_file(),'missing serial or signing key')
    need(32774<=iso.stat().st_size<=24*1024*1024-4096,'bad ISO size')
    raw=iso.read_bytes()
    if envelope:
        need(raw[:8]==b'NULKIMG1' and not len(raw)%512,'invalid kernel envelope')
    else:
        need(raw[32769:32774]==b'CD001','expected ISO9660')
    out=iso.parent/'https'
    out.mkdir()
    rows={};deps={};versions={}
    def emit(name,rev,data):
        need(name not in rows and len(rows)<16,'duplicate or excess package: '+name)
        rows[name]=repo.ROW.pack(name.encode(),rev,len(data),repo.sha(data))
        versions[name]=rev
        (out/(name+'.bin')).write_bytes(data)
    def package(data,internal=False):
        if data.startswith(b'NPKG\0\0\0\2'):
            name,rev,doc,requires,_,parts=npkg.unpack2(data)
            deps[name]=requires
        else:
            name,rev,_=npkg.parse(data)
            doc=data;parts={}
        need(internal or name!='gitrefs','gitrefs is reserved')
        emit(name,rev,doc)
        for leaf,b in parts.items():(out/leaf).write_bytes(b)
    emit('hello',serial,repo.HELLO)
    for file in packages:package(npkg.read2(file))
    emit('system',serial,raw)
    package(snapshot(out,serial),True)
    npkg.graph85(deps,versions)
    msg=b'NUL7'+struct.pack('>I',serial)+b''.join(rows.values())
    sig=sp.check_output(['openssl','dgst','-sha256','-sign',repo.KEY],input=msg)
    repo.parse(msg+sig)
    (out/'index.bin').write_bytes(msg+sig)
    print('[ HTTPS ] Signed release',serial,', '.join(rows))
    return out
if __name__=='__main__':
    try:publish(int(sys.argv[1]),Path(sys.argv[2]),list(map(Path,sys.argv[3:])))
    except (OSError,ValueError,sp.CalledProcessError) as e:sys.exit('Release failed: '+str(e))

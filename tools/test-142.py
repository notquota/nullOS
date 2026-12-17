"""Local user program build, script semantics and NullOS loader checks."""
import subprocess as sp
import tempfile
from pathlib import Path

def run(*cmd):
    sp.run(cmd,check=True,timeout=60)

with tempfile.TemporaryDirectory(prefix='npy-') as tmp:
    d=Path(tmp)
    run('bash','userspace/npy/build.sh',d,'16')
    run('bash','userspace/native/native.sh',d)
    py1,py2=(d/'npy'/name for name in ('python1','python2'))
    run('gcc','-std=c11','-Wall','-Wextra','-Werror','-Os','-I.','-no-pie','-Wl,-z,noexecstack',
        'userspace/ch9/model.c','kernel/process/elf.c','kernel/process/native.c','kernel/process/user_task.c',
        d/'libnull.so.blob.o','-o',d/'loader')
    run(d/'loader',py1,py2,py1)
    def script(exe,src,expected,code=0):
        f=d/'example.py'
        f.write_text(src)
        got=sp.run([exe,f],timeout=3,capture_output=True,text=True)
        if got.returncode!=code or got.stdout!=expected:
            raise AssertionError((src,code,expected,got.returncode,got.stdout))
    for exe in (py1,py2):
        assert sp.check_output([exe,d/'npy/demo.py'],timeout=3)==b'Hello from NullOS!\nSum: 15\n'
        script(exe,'x = 0\nfor i in range(1, 6):\n    x = x + i\nprint "sum", x\n','sum 15\n')
        script(exe,'print 5 + 3 * 2, -7/2, -7%2, "a"*3\n','11 -4 1 aaa\n')
        script(exe,'x=3\nwhile x:\n    if x == 2:\n        print "two"\n    else:\n        print x\n    x=x-1','3\ntwo\n1\n')
        script(exe,'print 2/0','NPy line 1: division by zero\n',1)
        script(exe,'import subprocess','NPy line 1: syntax error\n',1)
        script(exe,'print "x"*99999','NPy line 1: string too long\n',1)
    script(py2,'n = 1\nn += 4\nprint n // 2, len("hey"), int("5")','2 3 5\n')
    script(py1,'n = 1\nn += 4','NPy line 2: syntax error\n',1)
    print('PASS: NPy modes, scripts, errors and bounds')

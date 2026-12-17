"""Check production builds and ensure the VM never depends on a host daemon."""
from pathlib import Path
import subprocess as sp,tempfile
with tempfile.TemporaryDirectory() as tmp:
    t=Path(tmp)
    def compile_unit(name,source,*flags):
        obj=t/name
        sp.run(['gcc','-std=c11','-Wall','-Wextra','-Werror','-ffreestanding','-m64',
                '-Os','-fno-pie','-mno-red-zone','-mgeneral-regs-only',*flags,
                '-c',source,'-o',obj],check=True)
        return obj
    compile_unit('radio.o','kernel/drivers/wifi/ath10k/firmware.c','-DNULLOS_NO_QCA_BLOBS')
    obj=compile_unit('shell.o','kernel/shell/commands.c','-DNULLOS_BUILD_SERIAL=18u')
    refs=set(sp.check_output(['nm','-u',obj],text=True).split())
    assert 'https12_get' in refs and not refs.intersection({'socket_start','socket_pump','socket_done'})
    strings=obj.read_bytes()
    for text in (b'Windows helper',b'COM1',b'--helper',b'G FETCH',b'U SOURCE',b'U KERNEL',
                 b'host staging',b'One-time host code',b'NullOS-staged',b'Host ISO'):
        assert text not in strings,text
    assert b'gnano' in strings and b'NullOS 14.4' in strings
    assert not Path('kernel/shell/wifi.inc').exists()
    build=Path('tools/build-144.sh').read_text()
    assert 'publish144.py' in build and 'publish10.py' not in build and 'NullRepo' not in build
    print('PASS: production shell uses HTTPS, no host RPCs, guest editor and optional radio firmware')

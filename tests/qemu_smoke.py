#!/usr/bin/env python3
"""Real firmware integration tests using QMP and the QEMU debug port."""
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.run_vm import command

class VM:
    def __init__(self,changes=None):
        self.tmp=tempfile.TemporaryDirectory(prefix='uefi-test-',dir=ROOT/'build')
        self.folder=Path(self.tmp.name);self.log=self.folder/'debug.log'
        disk=self.folder/'disk.img';shutil.copyfile(ROOT/'build/bootmanager.img',disk)
        for target,data in (changes or {}).items():
            source=self.folder/'replacement'
            source.write_bytes(data.encode('ascii') if isinstance(data,str) else data)
            subprocess.run(['mcopy','-o','-i',str(disk),str(source),'::'+target],check=True)
        self.errors=(self.folder/'qemu.log').open('w')
        self.process=subprocess.Popen(command(disk,True,str(self.folder/'qmp.sock'),self.log,self.folder/'vars.fd'),stdout=self.errors,stderr=self.errors)
        try:
            self.wait(lambda:(self.folder/'qmp.sock').exists(),'QMP socket')
            self.socket=socket.socket(socket.AF_UNIX);self.socket.settimeout(10);self.socket.connect(str(self.folder/'qmp.sock'))
            self.io=self.socket.makefile('rwb',buffering=0);self.io.readline();self.cmd('qmp_capabilities')
            self.wait(lambda:'MENU ready' in self.logs(),'boot menu')
        except Exception:
            self.close();raise

    def logs(self):return self.log.read_text(errors='replace') if self.log.exists() else ''
    def wait(self,predicate,description,timeout=20):
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            if predicate():return
            if self.process.poll() is not None:raise AssertionError(f'QEMU exited while waiting for {description}: {self.logs()}')
            time.sleep(.05)
        raise AssertionError(f'Timed out waiting for {description}: {self.logs()}')
    def cmd(self,name,arguments=None):
        self.io.write((json.dumps({'execute':name,**({'arguments':arguments} if arguments else {})})+'\n').encode())
        while True:
            line=self.io.readline()
            if not line:raise EOFError('QMP closed')
            response=json.loads(line)
            if 'error' in response:raise AssertionError(response)
            if 'return' in response:return response['return']
    def key(self,key):
        self.cmd('send-key',{'keys':[{'type':'qcode','data':key}],'hold-time':80})
        time.sleep(.2)
    def screenshot(self,name):
        path=self.folder/'screen.ppm';self.cmd('screendump',{'filename':str(path)})
        with Image.open(path) as img:img.save(ROOT/'build'/name)
    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        if hasattr(self,'io'):self.io.close()
        if hasattr(self,'socket'):self.socket.close()
        self.errors.close();self.tmp.cleanup()
    def __enter__(self):return self
    def __exit__(self,*_):self.close()

def main():
    boot=(ROOT/'config/boot.ini').read_text();theme=(ROOT/'config/theme.ini').read_text()
    with VM() as vm:
        vm.screenshot('boot-preview.png');vm.key('ret')
        vm.wait(lambda:'DIAGNOSTICS started' in vm.logs(),'diagnostic image')
        vm.screenshot('diagnostics-preview.png');vm.key('spc')
        vm.wait(lambda:'Entry returned: Success' in vm.logs(),'return to menu')
        vm.key('end');vm.key('ret');vm.process.wait(timeout=10)
        assert 'ACTION shutdown' in vm.logs()
        print('PASS: graphical boot, EFI chainload, return to menu, keyboard navigation, shutdown',flush=True)
    timed=boot.replace('timeout = 0','timeout = 2').replace('options =','options = test-option=present')
    with VM({'/EFI/BootManager/boot.ini':timed}) as vm:
        vm.wait(lambda:'DIAGNOSTICS started' in vm.logs(),'automatic boot')
        vm.screenshot('load-options-preview.png');vm.key('spc')
        vm.wait(lambda:'RETURN' in vm.logs(),'return from timed boot')
        time.sleep(2.2);assert vm.logs().count('DIAGNOSTICS started')==1
        print('PASS: countdown launches default exactly once',flush=True)
    with VM({'/EFI/BootManager/boot.ini':timed}) as vm:
        vm.key('down');time.sleep(2.2)
        assert 'START' not in vm.logs() and 'ACTION' not in vm.logs()
        print('PASS: keyboard input cancels automatic boot',flush=True)
    missing=boot.replace('/EFI/BootManager/diagnostics.efi','/EFI/BootManager/absent.efi')
    with VM({'/EFI/BootManager/boot.ini':missing}) as vm:
        vm.key('ret');vm.wait(lambda:'Cannot load entry' in vm.logs(),'missing image error')
        vm.screenshot('missing-entry-preview.png')
        print('PASS: missing EFI image leaves a usable menu with an error',flush=True)
    with VM({'/EFI/BootManager/boot.ini':boot.replace('timeout = 0','timeout = nope')}) as vm:
        assert 'invalid configuration' in vm.logs()
        vm.screenshot('invalid-config-preview.png')
        print('PASS: malformed configuration uses recovery menu',flush=True)
    import io
    bmp=io.BytesIO();Image.new('RGB',(100,60),(100,50,200)).save(bmp,format='BMP')
    custom=theme.replace('wallpaper =','wallpaper = /EFI/BootManager/test.bmp').replace('wallpaper_dim = 45','wallpaper_dim = 0')
    with VM({'/EFI/BootManager/theme.ini':custom,'/EFI/BootManager/test.bmp':bmp.getvalue()}) as vm:
        assert 'Cannot' not in vm.logs()
        vm.screenshot('wallpaper-preview.png')
        with Image.open(ROOT/'build/wallpaper-preview.png') as img:assert img.getpixel((0,0))==(100,50,200)
        print('PASS: firmware BMP wallpaper decoder renders expected pixels',flush=True)
    with VM({'/EFI/BootManager/theme.ini':custom,'/EFI/BootManager/test.bmp':b'invalid bitmap'}) as vm:
        assert 'Wallpaper must be a 24-bit BMP' in vm.logs()
        print('PASS: malformed wallpaper falls back without crashing',flush=True)
    print('All UEFI integration checks passed.',flush=True)

if __name__=='__main__':main()

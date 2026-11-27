#!/usr/bin/env python3
"""Boot the development image under OVMF; no host disks are attached."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
ROOT=Path(__file__).resolve().parents[1]

def command(image, headless=False, qmp=None, debug_log=None, variables=None):
    firmware=Path(os.environ.get('OVMF_CODE','/usr/share/edk2/x64/OVMF_CODE.4m.fd'))
    template=Path(os.environ.get('OVMF_VARS','/usr/share/edk2/x64/OVMF_VARS.4m.fd'))
    variables=Path(variables or ROOT/'build/OVMF_VARS.fd')
    if not firmware.is_file() or not template.is_file(): raise FileNotFoundError('Set OVMF_CODE and OVMF_VARS to your OVMF firmware files.')
    if not variables.exists(): shutil.copyfile(template,variables)
    args=['qemu-system-x86_64','-name','Prism Boot Manager development','-machine','q35',
          '-accel','kvm' if os.access('/dev/kvm',os.R_OK|os.W_OK) else 'tcg',
          '-m','256M','-net','none','-drive',f'if=pflash,format=raw,readonly=on,file={firmware}',
          '-drive',f'if=pflash,format=raw,file={variables}',
          '-drive',f'format=raw,if=virtio,file={Path(image).resolve()}',
          '-snapshot','-vga','std','-display','none' if headless else 'gtk',
          '-serial','none','-monitor','none','-debugcon',f'file:{debug_log or ROOT / "build/debug.log"}',
          '-global','isa-debugcon.iobase=0xe9']
    if qmp: args+=['-qmp',f'unix:{qmp},server=on,wait=off']
    return args

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--headless',action='store_true')
    p.add_argument('--image',type=Path,default=ROOT/'build/bootmanager.img')
    p.add_argument('--qmp')
    args=p.parse_args()
    subprocess.run(command(args.image,args.headless,args.qmp),check=True)

if __name__=='__main__': main()

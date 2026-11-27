#!/usr/bin/env python3
"""Build a disposable FAT disk image. Never touches a physical disk."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from settings.model import Configuration

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--config-dir',type=Path,default=ROOT/'config')
    p.add_argument('--output',type=Path,default=ROOT/'build/bootmanager.img')
    args=p.parse_args()
    output=args.output.resolve(); output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists() and not output.is_file(): raise ValueError('Output must be a regular image file.')
    cfg=Configuration.load(args.config_dir)
    with tempfile.TemporaryDirectory(prefix='image-',dir=output.parent) as tmp:
        tmp=Path(tmp); cfg.export(tmp)
        image=tmp/'disk.img'
        with image.open('wb') as f: f.truncate(64*1024*1024)
        subprocess.run(['mkfs.fat','-F','32','-n','BOOTMANAGER',str(image)],check=True,stdout=subprocess.DEVNULL)
        subprocess.run(['mcopy','-s','-i',str(image),str(tmp/'EFI'),'::/'],check=True)
        image.replace(output)
    print(f'Created {output} (64 MiB FAT32 development image)')

if __name__=='__main__': main()

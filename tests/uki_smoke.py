#!/usr/bin/env python3
"""Boot a supplied Linux UKI through Prism on an isolated MBR/UEFI test disk.

Only a copy of the UKI is attached. No host block devices or root filesystem are
exposed. The test overrides load options to enter the image's initramfs shell.
"""
import argparse
import json
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from settings.model import Configuration, Entry
from tools.run_vm import command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uki', type=Path, required=True,
                        help='Linux unified kernel image with /bin/sh in its initramfs')
    args = parser.parse_args()
    uki = args.uki.resolve()
    if not uki.is_file():
        parser.error(f'UKI does not exist: {uki}')
    artifacts = ROOT / 'build/uki-smoke'
    artifacts.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='uki-test-', dir=ROOT/'build') as tmp:
        folder = Path(tmp)
        model = Configuration.load(ROOT/'config')
        model.entries = [Entry('linux', 'Linux kernel test', 'Isolated initramfs test',
                               '/EFI/Linux/test.efi',
                               'console=ttyS0,115200 rdinit=/bin/sh loglevel=7')]
        model.boot['default'] = 'linux'
        model.boot['timeout'] = '0'
        model.export(folder)
        (folder/'EFI/Linux').mkdir()
        shutil.copyfile(uki, folder/'EFI/Linux/test.efi')
        image = folder/'disk.img'
        mib = max(128, ((uki.stat().st_size * 2 + 32*1024**2) // (1024**2)) + 1)
        with image.open('wb') as f:
            f.truncate(mib * 1024**2)
            mbr = bytearray(512)
            mbr[446:462] = struct.pack('<B3sB3sII', 0, b'\xfe\xff\xff',
                                      0xef, b'\xfe\xff\xff', 2048, mib*2048-2048)
            mbr[510:512] = b'\x55\xaa'
            f.write(mbr)
        subprocess.run(['mkfs.fat', '--offset', '2048', '-F', '32', str(image)],
                       check=True, stdout=subprocess.DEVNULL)
        subprocess.run(['mcopy', '-s', '-i', str(image)+'@@1048576',
                        str(folder/'EFI'), '::/'], check=True)
        debug = artifacts/'debug.log'
        qmp_path, serial_path = folder/'qmp.sock', folder/'serial.sock'
        argv = command(image, True, str(qmp_path), debug, folder/'vars.fd')
        argv[argv.index('-m')+1] = '1024M'
        argv[argv.index('-serial')+1] = f'unix:{serial_path},server=on,wait=off'
        data = b''
        qmp = serial = stream = None
        with (artifacts/'qemu.log').open('w') as log:
            proc = subprocess.Popen(argv, stdout=log, stderr=log)
            try:
                deadline = time.monotonic()+30

                def wait_for(predicate, label):
                    while not predicate():
                        if proc.poll() is not None:
                            raise RuntimeError(f'QEMU exited waiting for {label}')
                        if time.monotonic() > deadline:
                            raise TimeoutError(label)
                        time.sleep(.05)

                wait_for(lambda: qmp_path.exists() and serial_path.exists(), 'QEMU sockets')
                qmp = socket.socket(socket.AF_UNIX)
                qmp.settimeout(10)
                qmp.connect(str(qmp_path))
                stream = qmp.makefile('rwb', buffering=0)
                stream.readline()
                serial = socket.socket(socket.AF_UNIX)
                serial.settimeout(.2)
                serial.connect(str(serial_path))

                def cmd(name, arguments=None):
                    request = {'execute': name}
                    if arguments:
                        request['arguments'] = arguments
                    stream.write((json.dumps(request)+'\n').encode())
                    while True:
                        line = stream.readline()
                        if not line:
                            raise EOFError('QMP closed')
                        result = json.loads(line)
                        if 'error' in result:
                            raise RuntimeError(result)
                        if 'return' in result:
                            return

                cmd('qmp_capabilities')
                wait_for(lambda: debug.exists() and 'MENU ready' in debug.read_text(), 'Prism menu')
                screenshot = artifacts/'menu.ppm'
                cmd('screendump', {'filename': str(screenshot)})
                from PIL import Image
                with Image.open(screenshot) as img:
                    img.save(artifacts/'menu.png')
                screenshot.unlink()
                print('PASS: OVMF booted Prism from an MBR EFI partition.', flush=True)
                cmd('send-key', {'keys': [{'type': 'qcode', 'data': 'ret'}], 'hold-time': 80})
                deadline = time.monotonic()+45
                sent = False
                while time.monotonic() < deadline:
                    try:
                        chunk = serial.recv(65536)
                        if not chunk:
                            raise EOFError('Serial console closed')
                        data += chunk
                    except socket.timeout:
                        pass
                    if b'job control turned off' in data and not sent:
                        serial.sendall(b'echo PRISM_KERNEL_BEGIN; uname -r; echo PRISM_KERNEL_END\n')
                        sent = True
                    if b'\r\nPRISM_KERNEL_END\r\n' in data:
                        break
                normalized = data.replace(b'\r', b'')
                if b'\nPRISM_KERNEL_BEGIN\n' not in normalized or b'\nPRISM_KERNEL_END\n' not in normalized:
                    raise RuntimeError('Kernel/initramfs shell did not confirm execution; see build/uki-smoke/kernel-serial.log')
                version = normalized.split(b'\nPRISM_KERNEL_BEGIN\n', 1)[1].split(b'\nPRISM_KERNEL_END\n', 1)[0].strip().decode()
                print(f'PASS: Prism launched Linux {version}; initramfs shell executed uname.', flush=True)
                print('Scope: kernel/initramfs handoff, not a complete installed-system boot.', flush=True)
            finally:
                (artifacts/'kernel-serial.log').write_bytes(data)
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                if stream:
                    stream.close()
                if qmp:
                    qmp.close()
                if serial:
                    serial.close()


if __name__ == '__main__':
    main()

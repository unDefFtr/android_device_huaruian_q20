#!/usr/bin/env python3
"""Verify a Q20 source-built boot v2 image without device I/O."""
import argparse
import gzip
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile

PAGE = 2048
BOOT_SIZE = 33554432
D14_KERNEL = 'abfb22c5a29256d04e6ca1b7bd4196d5658b23a3fd615b3ce6e49c0122a4fe93'
OEM_KERNEL = '15fb11e7f275585332278b375b13bf383177352a1aedbd91fd6142db9901be71'
D14_DTB = 'fdf03933390fb17decb3656fbda2a7bd17db9a06bd5e737df7d8831743f4cf9a'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def entries(blob):
    result = {}
    pos = 0
    while pos + 110 <= len(blob):
        header = blob[pos:pos + 110]
        if header[:6] not in (b'070701', b'070702'):
            raise ValueError(f'invalid newc at {pos}')
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        pos += 110
        name = blob[pos:pos + fields[11] - 1].decode('utf-8', 'surrogateescape')
        pos = (pos + fields[11] + 3) & ~3
        data = blob[pos:pos + fields[6]]
        pos = (pos + fields[6] + 3) & ~3
        if name == 'TRAILER!!!':
            return result
        result.setdefault(name, []).append((fields[1], data))
    raise ValueError('missing newc trailer')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('boot', type=Path)
    ap.add_argument('--key', type=Path, required=True)
    ap.add_argument('--avbtool', type=Path, required=True)
    ap.add_argument('--dtbo', type=Path)
    ap.add_argument('--d14-kernel', action='store_true', help='require the historical D14 kernel')
    args = ap.parse_args()
    raw = args.boot.read_bytes()
    assert len(raw) == BOOT_SIZE, f'boot size {len(raw)}'
    assert raw[:8] == b'ANDROID!'
    kernel_size, _, ramdisk_size = struct.unpack_from('<III', raw, 8)
    page, version = struct.unpack_from('<II', raw, 36)
    assert page == PAGE and version == 2, (page, version)
    kernel_offset = PAGE
    ramdisk_offset = PAGE + ((kernel_size + PAGE - 1) // PAGE) * PAGE
    dtb_size, = struct.unpack_from('<I', raw, 1648)
    dtb_offset = ramdisk_offset + ((ramdisk_size + PAGE - 1) // PAGE) * PAGE
    kernel = raw[kernel_offset:kernel_offset + kernel_size]
    ramdisk = raw[ramdisk_offset:ramdisk_offset + ramdisk_size]
    dtb = raw[dtb_offset:dtb_offset + dtb_size]
    expected_kernel = D14_KERNEL if args.d14_kernel else OEM_KERNEL
    assert sha(kernel) == expected_kernel, sha(kernel)
    assert sha(dtb) == D14_DTB, sha(dtb)
    command = raw[64:576].split(b'\0', 1)[0].decode()
    assert command == 'bootopt=64S3,32N2,64N2', repr(command)
    tree = entries(gzip.decompress(ramdisk))
    assert 'init' in tree and tree['init'][0][1][:4] == b'\x7fELF'
    assert not sha(tree['init'][0][1]).startswith('b94bc804')  # historical diagnostic init
    forbidden = (b'q20-stage2', b'q20-storage.log', b'q20-boot-trace', b'q20_diag')
    for name, values in tree.items():
        assert not any(token in data for _, data in values for token in forbidden), name
    for suffix in ('mt6771', 'mt8788'):
        name = 'first_stage_ramdisk/fstab.' + suffix
        actual = tree[name][0][1].splitlines()
        expected = (Path(__file__).resolve().parents[1] / 'fstab.mt6771').read_bytes().splitlines()
        assert [line for line in actual if line and not line.startswith(b'#')] == [line for line in expected if line and not line.startswith(b'#')]
    with tempfile.TemporaryDirectory(dir=args.boot.parent) as verify:
        alias = Path(verify) / 'boot.img'
        alias.symlink_to(args.boot.resolve())
        subprocess.run([str(args.avbtool), 'verify_image', '--image', str(alias),
                        '--key', str(args.key)], check=True)
    if args.dtbo:
        assert args.dtbo.stat().st_size <= 8 * 1024 * 1024
        assert sha(args.dtbo.read_bytes()) == 'b693160653edf74c4c757c70efeecee1f494bdab60777aa527e34e75430252b8'
    print(f'PASS boot v2 kernel={sha(kernel)} dtb={sha(dtb)} ramdisk={ramdisk_size} init={sha(tree["init"][0][1])}')


if __name__ == '__main__':
    main()

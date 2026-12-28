#!/usr/bin/env python3
"""Derive the Q20 platform prebuilts from the UFS/Himax Android 11 firmware."""
import argparse
import gzip
import hashlib
import io
from pathlib import Path
import struct

OUT = Path(__file__).resolve().parents[1] / 'prebuilts'
BOOT_SHA = '6843ad9dcb985335c2f35af4e5ab74969a14f0aa32b25e62f1f3325d028aed6c'
DTBO_SHA = '05fc9843c9cb0ba88da2fadae1777e5e1412cdbde4e2c602e504213448b9a472'
IMAGE_SHA = 'd5e366df5d1eb89631c03b7e38ef59b899d37691c481a6bec0f0bc350f3c8f2f'


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f'Unexpected OEM input: {path}')
    return data


def kernel(boot):
    size, = struct.unpack_from('<I', boot, 8)
    page, = struct.unpack_from('<I', boot, 36)
    raw = bytearray(gzip.decompress(boot[page:page + size]))
    # Historical D14 compatibility only. This NOP masks EINVAL but writes to
    # slot zero, so netd still needs independent HASH keys on this kernel.
    raw[0x15f344:0x15f348] = bytes.fromhex('1f2003d5')
    if hashlib.sha256(raw).hexdigest() != IMAGE_SHA:
        raise SystemExit('Unexpected kernel after the MTK ARRAY-map fix')
    compressed = io.BytesIO()
    with gzip.GzipFile(fileobj=compressed, mode='wb', compresslevel=9, mtime=0) as gz:
        gz.write(raw)
    return compressed.getvalue()


def dtb(boot):
    kernel_size, _, ramdisk_size = struct.unpack_from('<III', boot, 8)
    page, = struct.unpack_from('<I', boot, 36)
    dt_size, = struct.unpack_from('<I', boot, 1648)
    offset = page + ((kernel_size + page - 1) // page) * page
    offset += ((ramdisk_size + page - 1) // page) * page
    data = boot[offset:offset + dt_size]
    if len(data) != dt_size or hashlib.sha256(data).hexdigest() != 'fdf03933390fb17decb3656fbda2a7bd17db9a06bd5e737df7d8831743f4cf9a':
        raise SystemExit('Unexpected embedded MTK DT table')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('boot', type=Path, help='complete OEM boot_a partition')
    parser.add_argument('dtbo', type=Path, help='complete OEM dtbo_a partition')
    parser.add_argument('--stock-kernel', action='store_true',
                        help='copy the exact OEM gzip stream instead of the historical D14 kernel')
    args = parser.parse_args()
    dtbo = checked(args.dtbo, DTBO_SHA)
    table_size, = struct.unpack_from('>I', dtbo, 4)
    boot = checked(args.boot, BOOT_SHA)
    size, = struct.unpack_from('<I', boot, 8)
    page, = struct.unpack_from('<I', boot, 36)
    outputs = {
        'Image.gz': boot[page:page + size] if args.stock_kernel else kernel(boot),
        'dtb.img': dtb(boot),
        'dtbo.img': dtbo[:table_size],
    }
    for name, data in outputs.items():
        path = OUT / name
        if path.is_symlink() or (path.exists() and path.read_bytes() != data):
            raise SystemExit(f'Refusing to overwrite {path}')
    for name, data in outputs.items():
        path = OUT / name
        if not path.exists():
            with path.open('xb') as target:
                target.write(data)
        print(f'{hashlib.sha256(data).hexdigest()}  {name}')


if __name__ == '__main__':
    main()

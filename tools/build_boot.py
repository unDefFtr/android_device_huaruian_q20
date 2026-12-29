#!/usr/bin/env python3
"""Pack the Q20 source-built kernel/ramdisk/DT table as a signed boot v2 image."""
import argparse
from pathlib import Path
import subprocess
import tempfile

PAGE = 2048
SIZE = 33554432


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--build-top', type=Path, required=True)
    ap.add_argument('--key', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--patch-level', default='2026-11-01', help='Android security patch level')
    args = ap.parse_args()
    product = args.build_top / 'out/target/product/q20'
    mkbootimg = args.build_top / 'out/host/linux-x86/bin/mkbootimg'
    avbtool = args.build_top / 'out/host/linux-x86/bin/avbtool'
    kernel, ramdisk = product / 'kernel', product / 'ramdisk.img'
    dtb = args.build_top / 'device/huaruian/q20/prebuilts/dtb.img'
    for path in (mkbootimg, avbtool, kernel, ramdisk, dtb, args.key):
        if not path.is_file():
            raise SystemExit(f'missing build input: {path}')
    if ramdisk.stat().st_size > 15 << 20:
        raise SystemExit('Compressed ramdisk exceeds the Q20 LK window')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        raw = Path(temp) / 'boot.raw.img'
        subprocess.run([str(mkbootimg), '--kernel', str(kernel), '--ramdisk', str(ramdisk),
                        '--dtb', str(dtb), '--header_version', '2', '--base', '0x40000000',
                        '--pagesize', str(PAGE), '--kernel_offset', '0x80000',
                        '--ramdisk_offset', '0x15000000', '--tags_offset', '0x14000000',
                        '--dtb_offset', '0x14000000', '--cmdline', 'bootopt=64S3,32N2,64N2',
                        '--os_version', '16.0.0', '--os_patch_level', args.patch_level,
                        '--output', str(raw)], check=True)
        if raw.stat().st_size > SIZE - 69632:
            raise SystemExit(f'boot image exceeds AVB reserve: {raw.stat().st_size}')
        subprocess.run([str(avbtool), 'add_hash_footer', '--image', str(raw),
                        '--partition_size', str(SIZE), '--partition_name', 'boot',
                        '--algorithm', 'SHA256_RSA2048', '--key', str(args.key),
                        '--hash_algorithm', 'sha256', '--rollback_index', '0'], check=True)
        if raw.stat().st_size != SIZE:
            raise SystemExit(f'AVB did not produce a full partition: {raw.stat().st_size}')
        raw.replace(args.output)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as verify:
        alias = Path(verify) / 'boot.img'
        alias.symlink_to(args.output.resolve())
        subprocess.run([str(avbtool), 'verify_image', '--image', str(alias),
                        '--key', str(args.key)], check=True)
    print(args.output, args.output.stat().st_size)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Rebuild the physical Q20 D14 test release offline. Never accesses devices."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess as sp
import sys
import tempfile
import xml.etree.ElementTree as ET

import ab_ota
from ab_ota import digest, require

HERE = Path(__file__).resolve().parent
DEVICE = HERE.parent
KEY = ab_ota.TOP / 'external/avb/test/data/testkey_rsa2048.pem'
FSTABS = ('fstab.mt6771', 'fstab.mt8788')
PAGE = 2048


def check(directory, manifest):
    sp.run(['sha256sum', '-c', HERE / manifest], cwd=directory, check=True)


def fstab(original):
    # Preserve the separate MTK vendor and first-stage templates byte for byte.
    old, = [row for row in original.splitlines() if b' /data ' in row]
    policy, = [row for row in (DEVICE / FSTABS[0]).read_bytes().splitlines() if b' /data ' in row]
    require(b'fileencryption=' in policy and b'keydirectory=/metadata/vold/q20_d12_b' in policy,
            'Missing physical userdata encryption policy')
    return original.replace(old, policy)


def ramdisk(archive):
    # Repack only the two newc records. Preserve node IDs, modes and padding.
    missing = {'first_stage_ramdisk/' + name for name in FSTABS}
    result = bytearray()
    pos = 0
    while True:
        require(archive[pos:pos+6] == b'070701', 'Expected newc ramdisk')
        length = int(archive[pos+54:pos+62], 16)
        end = pos + 110 + int(archive[pos+94:pos+102], 16)
        name = archive[pos+110:end-1].decode()
        start = (end + 3) & ~3
        next_pos = (start + length + 3) & ~3
        if name == 'TRAILER!!!':
            require(not missing, 'Missing first-stage fstab')
            result += archive[pos:]
            return result
        if name in missing:
            missing.remove(name)
            data = fstab(archive[start:start+length])
            result += archive[pos:pos+54] + f'{len(data):08x}'.encode() + archive[pos+62:start]
            result += data + bytes(-len(data) % 4)
        else:
            result += archive[pos:next_pos]
        pos = next_pos


def boot(src, dst):
    raw = src.read_bytes()
    header = bytearray(raw[:PAGE])
    ksize, _, rsize = struct.unpack_from('<3I', header, 8)
    dsize, = struct.unpack_from('<I', header, 1648)
    offset = PAGE + (ksize + PAGE - 1) // PAGE * PAGE
    dt = offset + (rsize + PAGE - 1) // PAGE * PAGE
    kernel, table = raw[PAGE:PAGE+ksize], raw[dt:dt+dsize]
    rd = gzip.compress(ramdisk(gzip.decompress(raw[offset:offset+rsize])), compresslevel=9, mtime=0)
    require(len(rd) <= 15 << 20 and table.startswith(bytes.fromhex('d7b7ab1e')), 'LK layout mismatch')
    struct.pack_into('<I', header, 16, len(rd))
    ident = hashlib.sha1()
    for part in (kernel, rd, b'', b'', table):
        ident.update(part)
        ident.update(struct.pack('<I', len(part)))
    header[576:608] = ident.digest().ljust(32, b'\0')
    with dst.open('xb') as out:
        out.write(header)
        for part in (kernel, rd, table):
            out.write(part)
            out.write(bytes(-len(part) % PAGE))


def interaction(xml):
    table = ET.fromstring(xml)
    require(table.tag == 'SCNTABLE' and table.find("scenario[@powerhint='INTERACTION']") is None,
            'Unexpected power scenario table')
    return xml.replace(b'</SCNTABLE>', b'''    <scenario powerhint="INTERACTION">
        <data cmd="PERF_RES_SCHED_UCLAMP_MIN_TA" param1="60"></data>
    </scenario>
</SCNTABLE>''')


def bounded_hal(blob):
    # This MTK build forwards duration=0, which disables powerd's expiry timer.
    require(hashlib.sha256(blob).hexdigest() == '9093f6ee78c63c667ddf9d0f5cc3052432b4d7c05028a0c09c29baa2afc06b0b',
            'Unknown Power HAL')
    with tempfile.TemporaryDirectory() as temp:
        obj, code = Path(temp)/'interaction.o', Path(temp)/'interaction.bin'
        sp.run(['clang', '--target=aarch64-linux-android30', '-c', HERE/'d14-interaction.S', '-o', obj], check=True)
        sp.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text', obj, code], check=True)
        patch = code.read_bytes()
    start, end = 0x23a0, 0x23cc
    require(len(patch) == 0x241c - start and not any(patch[end-start:]), 'Unexpected branch layout')
    return blob[:start] + patch[:end-start] + blob[end:]


def replace(img, path, transform, epoch):
    def debug(command):
        return sp.check_output(['debugfs', '-R', command, img], stderr=sp.DEVNULL)

    old = debug('cat ' + path)
    data = transform(old)
    require(old and data != old, 'Expected original file: ' + path)
    with tempfile.TemporaryDirectory() as temp:
        payload = Path(temp)/'data'
        label = Path(temp)/'label'
        payload.write_bytes(data)
        debug(f'ea_get -f {label} {path} security.selinux')
        expected = label.read_bytes()
        commands = (f'rm {path}\nwrite data {path}\nsif {path} mode 0100644\n'
                    f'sif {path} uid 0\nsif {path} gid 0\nea_set -f label {path} security.selinux\n')
        sp.run(['debugfs', '-w', '-f', '-', img], cwd=temp, input=commands.encode(), check=True,
               env={**os.environ, 'E2FSPROGS_FAKE_TIME': str(epoch)}, stdout=sp.DEVNULL)
        label.unlink()
        debug(f'ea_get -f {label} {path} security.selinux')
        require(expected and label.read_bytes() == expected and debug('cat ' + path) == data, path)


def images(base, out):
    def avb(*args):
        return sp.check_output([sys.executable, base/'avbtool.py', *args], text=True)

    signing = ['--key', KEY, '--algorithm', 'SHA256_RSA2048']
    for part in ('boot', 'system', 'vendor', 'product'):
        name = part + '.img'
        src, dst = base/name, out/name
        if part == 'boot':
            boot(src, dst)
        else:
            shutil.copyfile(src, dst)
            if part == 'product':
                continue
            avb('erase_footer', '--image', dst)
            # Original ext4 transaction times, including the physical provisioning step.
            if part == 'system':
                rc = 'q20-dsu-keymint.rc'
                replace(dst, '/system/etc/init/' + rc, lambda _: (DEVICE/'init'/rc).read_bytes(), 0x6b2ece44)
            else:
                for file in FSTABS:
                    replace(dst, '/etc/' + file, fstab, 0x6b2ece60)
                replace(dst, '/lib64/android.hardware.power-service-mediatek.so', bounded_hal, 0x6b2fa3aa)
                replace(dst, '/etc/powerscntbl.xml', interaction, 0x6b2fa3aa)
            sp.run(['e2fsck', '-fn', dst], check=True)
        info = avb('info_image', '--image', src)
        props = re.findall(r"Prop: (com\.android\.build\.[^ ]+) -> '([^']+)'", info)
        require(len(props) == (2 if part == 'boot' else 3), 'Unexpected AVB properties')
        kind = 'add_hash_footer' if part == 'boot' else 'add_hashtree_footer'
        avb(kind, '--image', dst, '--partition_name', part, '--partition_size', str(src.stat().st_size),
            *signing, '--hash_algorithm', 'sha256', '--salt', re.search(r'Salt:\s+([0-9a-f]+)', info)[1],
            '--rollback_index', re.search(r'Rollback Index:\s+(\d+)', info)[1],
            *[arg for k, v in props for arg in ('--prop', k + ':' + v)])

    with tempfile.TemporaryDirectory() as tmp:
        pub = Path(tmp)/'testkey.avbpubkey'
        avb('extract_public_key', '--key', KEY, '--output', pub)
        chain = [f'{part}:{index}:{pub}' for part, index in [('boot', 3), ('vbmeta_system', 2), ('vbmeta_vendor', 4)]]
        for name, parts in [('vbmeta_system', ['system', 'product']), ('vbmeta_vendor', ['vendor']), ('vbmeta', [])]:
            args = [arg for part in parts for arg in ('--include_descriptors_from_image', out/(part + '.img'))]
            if not parts:
                args = [arg for desc in chain for arg in ('--chain_partition', desc)]
            avb('make_vbmeta_image', '--output', out/(name+'.img'), *signing, '--padding_size', str(8 << 20), *args)
        print(avb('verify_image', '--image', out/'vbmeta.img', '--key', KEY, '--follow_chain_partitions',
                  *[arg for desc in chain for arg in ('--expected_chain_partition', desc)]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('output', type=Path, help='new directory')
    parser.add_argument('--images-only', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    base, out = args.inputs.resolve(), args.output.resolve()
    check(base, 'inputs.sha256')
    require(digest(KEY).hex() == 'f1d5765a2bdfb92fb08aee021107c7ac1a7a3f590dafd853771c85375ef0fbd7',
            'Expected AOSP AVB fixture')
    out.mkdir()
    images(base, out)
    check(out, 'D14.sha256')
    shutil.copyfile(HERE/'D14.sha256', out/'SHA256SUMS')
    if not args.images_only:
        require(digest(ab_ota.KEY.with_suffix('.pk8')).hex() == '495675d32e89a149d5abe191f4e9c0e218b9068714e9b53a7c91e164a0741a23',
                'Expected AOSP OTA fixture')
        ab_ota.build(out, out/'Q20-D14-AB-OTA.zip')
        check(out, 'OTA.sha256')


if __name__ == '__main__':
    main()

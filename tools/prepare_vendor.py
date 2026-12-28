#!/usr/bin/env python3
"""Prepare system-side configuration for the Q20 UFS/Himax OEM vendor image."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

DEVICE = Path(__file__).resolve().parents[1]
OEM_SHA = '9001ba5eb677284a1240d977b5b07d9b6b8becbc167ee94c48cc90c24da0a1b8'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vendor', type=Path, help='raw Android 11 vendor_a.img')
    args = parser.parse_args()
    with args.vendor.open('rb') as image:
        if hashlib.file_digest(image, 'sha256').hexdigest() != OEM_SHA:
            raise SystemExit('Expected the unmodified Q20 Android 11 vendor image')

    def extract(name):
        data = subprocess.check_output(['debugfs', '-R', 'cat /etc/' + name, args.vendor],
                                       stderr=subprocess.DEVNULL)
        if not data:
            raise SystemExit(f'Missing OEM configuration: {name}')
        return data

    # Both SoC aliases have identical contents on this firmware. Never format
    # an existing encrypted volume if its keys are unavailable during a trial.
    fstab = extract('fstab.mt6771')
    rc = extract('init/hw/init.mt6771.rc')
    if fstab != extract('fstab.mt8788') or rc != extract('init/hw/init.mt8788.rc'):
        raise SystemExit('Unexpected MTK aliases')
    fstab = fstab.replace(b',formattable', b'').replace(
        b'keydirectory=/metadata/vold/metadata_encryption', b'keydirectory=/metadata/vold/q20_d12_b')
    data, = [line for line in (DEVICE / 'fstab.mt6771').read_bytes().splitlines() if b' /data ' in line]
    if data.replace(b',formattable', b'') not in fstab.splitlines():
        raise SystemExit('First and second stage userdata policies disagree')
    tune, = [line for line in rc.splitlines(keepends=True) if b'/system/bin/tune2fs ' in line]
    if not tune.rstrip().endswith(b'/dev/block/by-name/userdata'):
        raise SystemExit('Unexpected tune2fs command')

    manifest = ET.fromstring(extract('vintf/manifest.xml'))
    for name in ('android.hardware.keymaster', 'vendor.mediatek.hardware.keymaster_attestation'):
        hal, = manifest.findall(f"hal[name='{name}']")
        manifest.remove(hal)
    manifest.set('version', '5.0')
    reference = DEVICE.parents[2] / 'hardware/interfaces/security/keymint/aidl/default'
    for service in ('keymint', 'secureclock', 'sharedsecret'):
        fragment = reference / f'android.hardware.security.{service}-service.xml'
        manifest.extend(ET.parse(fragment).getroot().findall('hal'))
    ET.indent(manifest, space='    ')
    outputs = {
        'fstab': fstab,
        'init.rc': rc.replace(tune, b''),
        'manifest.xml': ET.tostring(manifest, encoding='utf-8'),
        'keymaster.rc': b'# This userdebug image uses software KeyMint.\n',
        'attestation.xml': b'<permissions/>\n',
    }
    out = DEVICE / 'prebuilts/oem-vendor'
    out.mkdir(exist_ok=True)
    for name, payload in outputs.items():
        path = out / name
        if path.is_symlink() or (path.exists() and path.read_bytes() != payload):
            raise SystemExit(f'Refusing to overwrite {path}')
    for name, payload in outputs.items():
        path = out / name
        if not path.exists():
            with path.open('xb') as stream:
                stream.write(payload)
        print(f'{hashlib.sha256(payload).hexdigest()}  {name}')


if __name__ == '__main__':
    main()

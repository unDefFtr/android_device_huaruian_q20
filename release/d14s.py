#!/usr/bin/env python3
"""Package and round-trip the source-built Q20 userdebug images. No device I/O."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import zipfile

import ab_ota
from ab_ota import TOP, digest, require

DEVICE = TOP / 'device/huaruian/q20'
PRODUCT = TOP / 'out/target/product/q20'
HOST = TOP / 'out/host/linux-x86'
KEY = TOP / 'external/avb/test/data/testkey_rsa2048.pem'
CERT = ab_ota.KEY.with_suffix('.x509.pem')
SIZE_MIB = {'system': 2304, 'product': 640, 'vendor': 432, 'boot': 32,
            'vbmeta_system': 8, 'vbmeta_vendor': 8, 'vbmeta': 8}


def run(*cmd):
    sp.run(cmd, check=True)


def read_ext4(image, filename):
    blob = sp.check_output(['debugfs', '-R', 'cat ' + filename, image], stderr=sp.DEVNULL)
    require(blob, f'Missing {filename} in {image.name}')
    return blob


def check_platform(out):
    system = out/'system.img'
    for name in ('fstab', 'init.rc', 'manifest.xml', 'keymaster.rc', 'attestation.xml'):
        path = '/system/etc/q20-vendor/' + name
        require(read_ext4(system, path) == (DEVICE/'prebuilts/oem-vendor'/name).read_bytes(), path)
        label = sp.check_output(['debugfs', '-R', f'ea_get {path} security.selinux', system])
        require(b'u:object_r:vendor_configs_file:s0' in label, f'Wrong SELinux context: {path}')
    for name in ('bin/hw/android.hardware.security.keymint-service', 'etc/init/q20-dsu-keymint.rc',
                 'system_ext/apex/com.android.vndk.v30.apex', 'apex/com.android.tethering.capex'):
        require(read_ext4(system, '/system/' + name) == (PRODUCT/'system'/name).read_bytes(), name)
    webview = 'app/webview/webview.apk'
    with sp.Popen(['debugfs', '-R', 'cat /' + webview, out/'product.img'], stdout=sp.PIPE) as proc:
        apk_hash = hashlib.file_digest(proc.stdout, 'sha256').digest()
    require(proc.returncode == 0 and apk_hash == digest(PRODUCT/'product'/webview),
            'Packaged WebView differs from this build')
    props = dict(line.split('=', 1) for line in read_ext4(system, '/system/build.prop').decode().splitlines()
                 if line.startswith('ro.') and '=' in line)
    require(props['ro.build.type'] == 'userdebug' and props['ro.product.system.device'] == 'q20'
            and props['ro.build.version.release'] == '16', 'Unexpected Android product')
    return props


def check_vintf(out, work):
    # Reflect init's pre-SELinux manifest bind without modifying vendor.img.
    vendor = work/'vendor'
    (vendor/'etc').mkdir(parents=True)
    for source, target in [('/etc/vintf', vendor/'etc'), ('/odm', vendor)]:
        run('debugfs', '-R', f'rdump {source} "{target}"', out/'vendor.img')
    require((vendor/'etc/vintf/compatibility_matrix.xml').is_file() and
            (vendor/'odm/etc/vintf').is_dir(), 'Incomplete OEM VINTF extraction')
    (vendor/'etc/vintf/manifest.xml').write_bytes(read_ext4(out/'system.img', '/system/etc/q20-vendor/manifest.xml'))
    paths = {'system': PRODUCT/'system', 'system_ext': PRODUCT/'system/system_ext',
             'product': PRODUCT/'product', 'vendor': vendor, 'odm': vendor/'odm', 'apex': work/'apex'}
    paths['apex'].mkdir()
    run('apexd_host', '--tool_path', HOST, *(f'--{name}_path={path}' for name, path in paths.items()))
    run('extract_kernel', '--input', PRODUCT/'kernel', '--output-version', work/'version',
        '--output-configs', work/'config')
    require((work/'version').read_text().strip() == '4.14.186', 'Unexpected kernel version')
    run('checkvintf', '--check-compat', '--kernel', f'{work}/version:{work}/config',
        '--property', 'ro.product.first_api_level=30',
        *[arg for name, path in paths.items() for arg in ('--dirmap', f'/{name}:{path}')])


def images(out, vendor, work):
    for name in ('system', 'product'):
        run('simg2img', PRODUCT/(name + '.img'), out/(name + '.img'))
    # AVB descriptors are at the original end of vendor. Read them from the
    # verified OEM input, then verify against the zero-extended physical image.
    shutil.copyfile(vendor, out/'vendor.img')
    os.truncate(out/'vendor.img', SIZE_MIB['vendor'] << 20)
    for name in ab_ota.DYNAMIC:
        run('e2fsck', '-fn', out/(name + '.img'))
    props = check_platform(out)
    check_vintf(out, work)
    run(sys.executable, DEVICE/'tools/build_boot.py', '--build-top', TOP, '--key', KEY,
        '--output', out/'boot.img', '--patch-level', props['ro.build.version.security_patch'])
    run(sys.executable, DEVICE/'tools/verify_boot.py', out/'boot.img', '--key', KEY,
        '--avbtool', HOST/'bin/avbtool', '--dtbo', DEVICE/'prebuilts/dtbo.img')
    pub = work/'testkey.avbpubkey'
    run('avbtool', 'extract_public_key', '--key', KEY, '--output', pub)
    chains = [f'{p}:{loc}:{pub}' for p, loc in [('boot', 3), ('vbmeta_system', 2), ('vbmeta_vendor', 4)]]
    for name, sources in [('vbmeta_system', [out/'system.img', out/'product.img']),
                          ('vbmeta_vendor', [vendor]), ('vbmeta', [])]:
        args = [arg for src in sources for arg in ('--include_descriptors_from_image', src)]
        if not sources:
            args = [arg for chain in chains for arg in ('--chain_partition', chain)]
        run('avbtool', 'make_vbmeta_image', '--output', out/(name + '.img'), '--key', KEY,
            '--algorithm', 'SHA256_RSA2048', '--padding_size', str(SIZE_MIB[name] << 20), *args)
    run('avbtool', 'verify_image', '--image', out/'vbmeta.img', '--key', KEY, '--follow_chain_partitions',
        *[arg for chain in chains for arg in ('--expected_chain_partition', chain)])
    for name, size in SIZE_MIB.items():
        require((out/(name + '.img')).stat().st_size == size << 20, f'Wrong {name} partition size')


def package(out, work):
    ota = out/'Q20-D14-S-AB-OTA.zip'
    ab_ota.build(out, ota)
    run('check_ota_package_signature', CERT, ota)
    import ota_utils
    with zipfile.ZipFile(ota) as bundle:
        offset, _ = ota_utils.GetZipEntryOffset(bundle, bundle.getinfo('payload.bin'))
    run('ota_extractor', f'--payload={ota}', f'--payload_offset={offset}', f'--output_dir={work}')
    with (out/'SHA256SUMS').open('x') as sums:
        for name in ab_ota.PARTITIONS:
            image = out/(name + '.img')
            checksum = digest(image)
            require(digest(work/image.name) == checksum, f'OTA extraction differs: {name}')
            print(f'{checksum.hex()}  {image.name}', file=sums)
        sums.write(ota.with_suffix('.zip.sha256').read_text())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('vendor', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    dest = args.output.absolute()
    require(not dest.exists() and not dest.is_symlink(), f'Output already exists: {dest}')
    require(__debug__, 'Release verification requires Python assertions')
    run(sys.executable, DEVICE/'tools/prepare_vendor.py', args.vendor)
    os.umask(0o077)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        work = Path(temp)
        # Keep multi-gigabyte signing intermediates off a small /tmp tmpfs.
        tempfile.tempdir = os.environ['TMPDIR'] = temp
        out = work/'release'
        out.mkdir()
        images(out, args.vendor, work)
        package(out, work)
        out.rename(dest)
    print('Verified seven images and signed full OTA:', dest)


if __name__ == '__main__':
    main()

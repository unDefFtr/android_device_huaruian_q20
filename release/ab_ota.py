#!/usr/bin/env python3
"""Build a full, slot-neutral A/B payload from the physical Q20 images. No USB I/O."""
import base64
import hashlib
import os
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile
import zipfile

TOP = Path(os.environ['ANDROID_BUILD_TOP']).resolve()


def require(condition, message):
    if not condition:
        raise SystemExit(message)


DYNAMIC = ('system', 'product', 'vendor')
PARTITIONS = (*DYNAMIC, 'boot', 'vbmeta_system', 'vbmeta_vendor', 'vbmeta')
KEY = TOP / 'build/make/target/product/security/testkey'
TOOLS = TOP / 'build/make/tools/releasetools'
ENGINE = TOP / 'system/update_engine'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').digest()


def load_tools(work):
    # upb randomizes map iteration. D14 signed the streaming entry first;
    # Python's protobuf writer preserves insertion order for this map.
    os.environ['PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION'] = 'python'
    # Generate bindings for the exact checked-out schema, not a stale pb2 file.
    sp.run(['aprotoc', '-I', TOOLS, '-I', ENGINE, '--python_out', work,
            TOOLS/'ota_metadata.proto', ENGINE/'update_metadata.proto'], check=True)
    sys.path[:0] = [str(work), str(TOOLS)]
    import ota_utils
    if 'ANDROID_HOST_OUT' in os.environ:
        ota_utils.OPTIONS.search_path = os.environ['ANDROID_HOST_OUT']
    return ota_utils


def metadata(tools, system):
    props = sp.check_output(['debugfs', '-R', 'cat /system/build.prop', system], text=True)
    build = dict(line.split('=', 1) for line in props.splitlines() if line.startswith('ro.build.') and '=' in line)
    proto = tools.ota_metadata_pb2.OtaMetadata
    meta = proto(type=proto.AB)
    meta.precondition.device.extend(['q20', 'Q20'])
    post = meta.postcondition
    post.device.append('Q20')
    post.build.append(build['ro.build.fingerprint'])
    post.build_incremental = build['ro.build.version.incremental']
    post.timestamp = int(build['ro.build.date.utc'])
    post.sdk_level = build['ro.build.version.sdk']
    post.security_patch_level = build['ro.build.version.security_patch']
    return meta


def generate(work, images, meta):
    info = work/'dynamic_partitions_info.txt'
    # Recovery can fall back to deleting source groups when snapshot creation
    # fails. Regular A/B instead requires enough space for both actual layouts.
    info.write_text('use_dynamic_partitions=true\nvirtual_ab=false\nvirtual_ab_compression=false\n'
                    'super_partition_groups=main\n'
                    f'super_main_group_size={sum(images[n].stat().st_size for n in DYNAMIC)}\n'
                    f'super_main_partition_list={" ".join(DYNAMIC)}\n')
    payload = work/'payload.bin'
    props = work/'payload_properties.txt'
    with tempfile.TemporaryDirectory(dir=work) as temp:
        key = Path(temp)/'testkey.pem'
        sp.run(['openssl', 'pkcs8', '-inform', 'DER', '-nocrypt', '-in', KEY.with_suffix('.pk8'),
                '-out', key], check=True)
        sp.run(['delta_generator', '--major_version=2', '--minor_version=0', '--max_threads=12',
                '--partition_names=' + ':'.join(images),
                '--new_partitions=' + ':'.join(str(p) for p in images.values()),
                f'--dynamic_partition_info_file={info}', '--disable_fec_computation=true',
                '--disable_verity_computation=true', f'--max_timestamp={meta.postcondition.timestamp}',
                f'--security_patch_level={meta.postcondition.security_patch_level}',
                f'--private_key={key}', f'--out_file={payload}'], check=True)
    pub = work/'testkey.pub'
    with pub.open('wb') as out:
        sp.run(['openssl', 'x509', '-in', KEY.with_suffix('.x509.pem'), '-pubkey', '-noout'], stdout=out, check=True)
    sp.run(['delta_generator', f'--in_file={payload}', f'--public_key={pub}'], check=True)
    sp.run(['delta_generator', f'--in_file={payload}', f'--properties_file={props}'], check=True)
    return payload, props


def verify(payload, props, images):
    from update_metadata_pb2 import DeltaArchiveManifest
    headers = dict(line.split('=', 1) for line in props.read_text().splitlines())
    with payload.open('rb') as src:
        header = src.read(24)
        magic, version, size, sig = struct.unpack('>4sQQI', header)
        require(magic == b'CrAU' and version == 2 and sig > 0, 'Expected signed v2 payload')
        raw = src.read(size)
        manifest = DeltaArchiveManifest.FromString(raw)
    require(not manifest.partial_update and not manifest.minor_version and manifest.signatures_size,
                'Not a signed full update')
    require(int(headers['FILE_SIZE']) == payload.stat().st_size and
                base64.b64decode(headers['FILE_HASH']) == digest(payload) and
                int(headers['METADATA_SIZE']) == len(header)+size and
                base64.b64decode(headers['METADATA_HASH']) == hashlib.sha256(header+raw).digest(),
                'Incorrect payload properties')
    require(headers.get('POWERWASH', '0') == '0' and headers.get('SWITCH_SLOT_ON_REBOOT', '1') == '1',
                'Unexpected wipe or slot policy')
    dynamic = manifest.dynamic_partition_metadata
    group, = dynamic.groups
    require(not dynamic.snapshot_enabled and not dynamic.vabc_enabled and group.name == 'main'
                and tuple(group.partition_names) == DYNAMIC and group.size == sum(images[n].stat().st_size for n in DYNAMIC),
                'Unexpected group or unsafe snapshot fallback')
    require(sorted(p.partition_name for p in manifest.partitions) == sorted(PARTITIONS), 'Unexpected partitions')
    for part in manifest.partitions:
        path = images[part.partition_name]
        require(not part.HasField('old_partition_info') and not part.run_postinstall and
                    part.new_partition_info.size == path.stat().st_size and part.new_partition_info.hash == digest(path),
                    'Partition mismatch: ' + part.partition_name)


def package(tools, work, output, meta, payload, props):
    unsigned = work/'unsigned.zip'
    with zipfile.ZipFile(unsigned, 'x', compression=zipfile.ZIP_STORED) as bundle:
        for file in (payload, props):
            bundle.write(file, file.name)
        bundle.write(KEY.with_suffix('.x509.pem'), 'META-INF/com/android/otacert')
    try:
        properties = (tools.StreamingPropertyFiles(), tools.AbOtaPropertyFiles())
        tools.FinalizeMetadata(meta, str(unsigned), str(output),
                               needed_property_files=properties, package_key=str(KEY))
    finally:
        tools.common.Cleanup()
    with zipfile.ZipFile(output) as bundle:
        require(bundle.getinfo('payload.bin').compress_type == zipfile.ZIP_STORED and
                    'META-INF/com/google/android/update-binary' not in bundle.namelist() and
                    bundle.read('payload_properties.txt') == props.read_bytes(), 'Invalid A/B ZIP')
        with bundle.open('payload.bin') as entry:
            require(hashlib.file_digest(entry, 'sha256').digest() == digest(payload), 'Signed payload changed')
    checksum = digest(output).hex()
    output.with_suffix('.zip.sha256').write_text(f'{checksum}  {output.name}\n')
    print(output, output.stat().st_size, checksum)


def build(rom, output):
    images = {name: rom/(name+'.img') for name in PARTITIONS}
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        work = Path(temp)
        tools = load_tools(work)
        meta = metadata(tools, images['system'])
        payload, props = generate(work, images, meta)
        verify(payload, props, images)
        package(tools, work, work/output.name, meta, payload, props)
        for file in (output, output.with_suffix('.zip.sha256')):
            (work/file.name).replace(file)



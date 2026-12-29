#!/usr/bin/env bash
# Run from a dedicated checkout of platform/lineage.locked.xml. No device I/O.
set -eo pipefail
if [[ $# != 4 ]]; then
    echo 'Usage: bash device/huaruian/q20/release/build_d14s.sh BOOT_A DTBO_A VENDOR_A NEW_OUTPUT_DIR' >&2
    exit 2
fi
boot=$(realpath -e "$1")
dtbo=$(realpath -e "$2")
vendor=$(realpath -e "$3")
dest=$(realpath -m "$4")
[[ ! -e $4 && ! -L $4 ]] || { echo "Output already exists: $4" >&2; exit 1; }
q20=device/huaruian/q20
[[ -f build/envsetup.sh && $q20/release/build_d14s.sh -ef $0 ]] || {
    echo 'Run from the platform root with the Q20 device tree installed' >&2; exit 1;
}
for tool in git openssl debugfs e2fsck; do command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }; done
host_python=$(command -v python3)
"$host_python" -c 'import google.protobuf; from hashlib import file_digest'
export OUT_DIR=out Q20_BOOT_DIAG=false Q20_AVB_KEY=external/avb/test/data/testkey_rsa2048.pem
unset OUT_DIR_COMMON_BASE ALLOW_MISSING_DEPENDENCIES Q20_AVB_BOOT_KEY
python3 "$q20/tools/prepare_prebuilts.py" "$boot" "$dtbo"
python3 "$q20/tools/prepare_vendor.py" "$vendor"
python3 "$q20/tools/check_config.py" --quiet
"$q20/platform/apply-patches.sh" "$PWD"

# envsetup and lunch use non-zero return codes for feature probes.
set +e
source build/envsetup.sh || exit 1
lunch lineage_q20 bp4a userdebug || exit 1
set -e
product=out/target/product/q20
m -j"${JOBS:-12}" systemimage productimage "$product/kernel" "$product/ramdisk.img" \
    avbtool mkbootimg simg2img fec checkvintf apexd_host extract_kernel \
    delta_generator aprotoc zip2zip signapk check_ota_package_signature ota_extractor
export ANDROID_BUILD_TOP=$PWD ANDROID_HOST_OUT=$PWD/out/host/linux-x86
export PATH="$ANDROID_HOST_OUT/bin:$PATH"
"$host_python" "$q20/release/d14s.py" "$vendor" "$dest"

#!/bin/sh
set -eu

platform_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source_root=${1:-$(pwd)}
source_root=$(CDPATH= cd -- "$source_root" && pwd)

cd "$source_root"

# repo sync can succeed while leaving a 134-byte LFS pointer on disk.
echo '94f90645e2067a893e7fa8e4ba9af9db952d87d93a4aac379c58ede83d62f1bd  external/chromium-webview/prebuilt/arm64/webview.apk' | sha256sum -c -

apply() {
    project=$1
    patch=$platform_dir/patches/$2
    if [ ! -e "$project/.git" ]; then
        echo "missing repo checkout: $project" >&2
        exit 1
    fi
    if git -C "$project" apply --reverse --check "$patch" 2>/dev/null; then
        return
    fi
    if [ "$phase" = check ]; then
        git -C "$project" apply --check "$patch"
    else
        git -C "$project" apply "$patch"
    fi
}

# Preflight all independent changes before modifying any project.
for phase in check apply; do
    apply packages/modules/Connectivity 01-connectivity.patch
    apply packages/modules/Bluetooth 02-bluetooth-mt6771.patch
    apply frameworks/native 03-libgui.patch
    apply frameworks/av 04-audio.patch
    apply system/core 05-init-cgroups.patch
    apply system/core 06-init-fs_mgr.patch
    apply build/make 07-build-vintf.patch
    apply prebuilts/vndk/v30 08-vndk30.patch
    apply packages/modules/vndk 09-vndk30-apex.patch
    apply build/make 10-gsi-skip-mount.patch
    apply kernel/configs 11-kernel-configs.patch
    apply hardware/interfaces 12-hardware-interfaces.patch
    apply system/apex 13-system-apex.patch
    apply system/sepolicy 14-sepolicy.patch
    apply hardware/interfaces 15-keymint.patch
    apply system/sepolicy 16-keymint-label.patch
    apply hardware/interfaces 17-boot-control.patch
    apply system/extras 18-bootctl.patch
    apply system/core 19-oem-vendor.patch
    apply system/sepolicy 20-oem-vendor-label.patch
    apply frameworks/native 21-display-dpi.patch
done

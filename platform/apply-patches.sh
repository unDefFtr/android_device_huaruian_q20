#!/bin/sh
set -eu

platform_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source_root=${1:-$(pwd)}
source_root=$(CDPATH= cd -- "$source_root" && pwd)

apply() {
    project=$1
    patch=$2
    repo_dir=$source_root/$project
    if [ ! -d "$repo_dir/.git" ] && [ ! -f "$repo_dir/.git" ]; then
        echo "missing repo checkout: $project" >&2
        exit 1
    fi
    git -C "$repo_dir" apply --check "$platform_dir/patches/$patch"
    git -C "$repo_dir" apply "$platform_dir/patches/$patch"
}

apply packages/modules/Connectivity 01-connectivity.patch
apply packages/modules/Bluetooth 02-bluetooth-mt6771.patch
apply frameworks/native 03-libgui.patch
apply frameworks/av 04-audio.patch
apply system/core 05-init-cgroups.patch
apply system/core 06-init-fs_mgr.patch
apply build/make 07-build-vintf.patch
apply prebuilts/vndk/v30 08-vndk30.patch

#!/usr/bin/env bash
#
# Copyright (C) 2026 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#
# Q20 (huaruian) — setup-makefiles.sh 骨架
#
# 作用: 根据 vendor/huaruian/q20/proprietary-files.txt（+ 已提取的 blob）
#       生成 vendor/huaruian/q20/{Android.mk,BoardConfigVendor.mk,q20-vendor.mk}。
#
# 前置条件:
#   1) 在 LineageOS 源码树根（$ANDROID_BUILD_TOP）或 -r 指定根下运行；
#   2) 存在 LineageOS extract-utils；
#   3) proprietary-files.txt 已由 T3 写好（本仓库不提交它）。
#
# TODO(T4-confirm): LOS 23 extract-utils 的确切入口与参数（setup-makefiles.py?
#   集成到 extract-files 流程?）由上游调研代理确认；本骨架只做探测+报错，不生成内容。
#
set -euo pipefail

DEVICE="q20"
VENDOR="huaruian"
MY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LINEAGE_ROOT="${ANDROID_BUILD_TOP:-$(cd "$MY_DIR/../../.." && pwd)}"
PROPRIETARY_FILES="$MY_DIR/proprietary-files.txt"
EXTRACT_UTILS="$LINEAGE_ROOT/tools/extract-utils"

usage() {
    cat <<EOF
用法: $(basename "$0") [-r <LOS 源码根>]

  -r DIR   LineageOS 源码树根（默认 \$ANDROID_BUILD_TOP 或本脚本向上 3 层）
EOF
}

while getopts "r:h" opt; do
    case "$opt" in
        r) LINEAGE_ROOT="$OPTARG" ;;
        h) usage; exit 0 ;;
        *) usage; exit 2 ;;
    esac
done

fail() { echo "ERROR: $*" >&2; exit 1; }

[ -f "$PROPRIETARY_FILES" ] || fail "缺少 $PROPRIETARY_FILES（T3 产出；本仓库默认不提交它）"
[ -d "$EXTRACT_UTILS" ] || fail "找不到 $EXTRACT_UTILS（需要 LineageOS 源码树 + extract-utils）"

# 探测 setup-makefiles 入口（TODO(T4-confirm)）
for cand in \
    "$EXTRACT_UTILS/setup_makefiles/setup_makefiles.py" \
    "$EXTRACT_UTILS/setup-makefiles.py" \
    "$EXTRACT_UTILS/extract-utils.py" \
    "$EXTRACT_UTILS/extract_utils.sh" ; do
    if [ -f "$cand" ]; then
        echo "==> 找到候选入口: $cand"
        # 与 extract-files.sh 一致：参数形态未确认前不执行，避免生成错误 mk 覆盖 vendor 目录。
        fail "参数形态待 T4 确认（TODO(T4-confirm)）；Phase-1 不执行"
    fi
done

fail "$EXTRACT_UTILS 下未找到已知的 setup-makefiles 入口（TODO(T4-confirm)）"

#!/usr/bin/env bash
#
# Copyright (C) 2026 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#
# Q20 (huaruian) — extract-files.sh 骨架
#
# 作用: 从「设备在线（adb）」或「本地镜像目录」提取 proprietary blob 列表，
#       生成 vendor/huaruian/q20/ 下的 blob 与 Android.mk 片段。
#
# 前置条件:
#   1) 在 LineageOS 源码树根（$ANDROID_BUILD_TOP）或 -r 指定的源码根下运行；
#   2) 存在 LineageOS extract-utils（tools/extract-utils/）；
#   3) proprietary-files.txt 存在（由 T3 产出，本仓库默认不提交）；
#   4) 有设备（adb）或 -s 指定的本地镜像/文件目录。
#
# 当前工作区【没有设备连接】（无 adb/fastboot），所以本脚本在 Phase-1 只会
# 做前置检查并退出，不拉取任何东西。
#
# TODO(T4-confirm): extract-utils 在 LOS 23 的确切调用方式（.sh 还是 .py）
#   正在由上游调研代理确认；本脚本按两种形态都探测，优先 python 实现。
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
用法: $(basename "$0") [-s <本地镜像目录>] [-r <LOS 源码根>]

  -s DIR   从本地目录提取（需含 vendor/ 或 product/ 子树），而不是从 adb 设备
  -r DIR   LineageOS 源码树根（默认 \$ANDROID_BUILD_TOP 或本脚本向上 3 层）

无参数时默认走 adb 设备路径（当前环境无设备，会直接报错退出）。
EOF
}

SRC=""
while getopts "s:r:h" opt; do
    case "$opt" in
        s) SRC="$OPTARG" ;;
        r) LINEAGE_ROOT="$OPTARG" ;;
        h) usage; exit 0 ;;
        *) usage; exit 2 ;;
    esac
done

fail() { echo "ERROR: $*" >&2; exit 1; }

[ -f "$PROPRIETARY_FILES" ] || fail "缺少 $PROPRIETARY_FILES（T3 产出；本仓库默认不提交它）"
[ -d "$EXTRACT_UTILS" ] || fail "找不到 $EXTRACT_UTILS（需要 LineageOS 源码树 + extract-utils）"

# extract-utils 两种形态探测（TODO(T4-confirm) 之后应只保留一种）
PY_HELPER=""
SH_HELPER=""
[ -f "$EXTRACT_UTILS/extract_files/extract_files.py" ] && PY_HELPER="$EXTRACT_UTILS/extract_files/extract_files.py"
[ -f "$EXTRACT_UTILS/extract-files.py" ] && PY_HELPER="$EXTRACT_UTILS/extract-files.py"
[ -f "$EXTRACT_UTILS/extract_utils.sh" ] && SH_HELPER="$EXTRACT_UTILS/extract_utils.sh"

if [ -z "$SRC" ]; then
    if ! command -v adb >/dev/null 2>&1; then
        fail "没有 adb，也没有用 -s 指定本地镜像目录。本工作区 Phase-1 无设备连接。"
    fi
    echo "==> 从 adb 设备提取（需要设备已 root / 可 adb pull）"
else
    [ -d "$SRC" ] || fail "-s 指定的目录不存在: $SRC"
    echo "==> 从本地镜像目录提取: $SRC"
fi

# TODO(T3): 清理旧的 blob：extract-utils 会自己处理，不要手写 rm -rf vendor/。
if [ -n "$PY_HELPER" ]; then
    echo "==> python 形态: $PY_HELPER"
    # TODO(T4-confirm): 参数形态（--device/--vendor/--srcdir/--blobs/--section 等）待确认。
    #   参考调用（待复核，勿直接当结论）:
    #   python3 "$PY_HELPER" \
    #       --device "$DEVICE" --vendor "$VENDOR" \
    #       --root "$LINEAGE_ROOT" \
    #       --srcdir "$SRC" \
    #       --blobs "$PROPRIETARY_FILES"
    fail "extract-utils python 参数形态待 T4 确认（TODO(T4-confirm)）；Phase-1 不执行"
elif [ -n "$SH_HELPER" ]; then
    echo "==> shell 形态: $SH_HELPER"
    # shell 形态是 LOS 20 及更早的经典用法:
    # shellcheck source=/dev/null
    # . "$SH_HELPER"
    # setup_vendor "$DEVICE" "$VENDOR" "$LINEAGE_ROOT"
    # extract "$PROPRIETARY_FILES" "$SRC"
    fail "extract-utils shell 形态在 LOS 23 是否仍可用待 T4 确认（TODO(T4-confirm)）；Phase-1 不执行"
else
    fail "$EXTRACT_UTILS 下未找到已知的 extract-utils 入口（TODO(T4-confirm)）"
fi

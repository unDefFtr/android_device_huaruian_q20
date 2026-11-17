#
# Copyright (C) 2026 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#
# device.mk — Q20 (HuaRuiAn) — Phase-1 minimal skeleton.
# 证据来源见同目录 README.md「数据来源表」。
#

DEVICE_PATH := device/huaruian/q20

# ============================================================
# Vendor blobs
#   proprietary-files.txt 由 T3 产出（本仓库不提交该文件），
#   extract-files.sh 会生成 vendor/huaruian/q20/ 下的 blobs + q20-vendor.mk。
#   Phase-1 在 LOS 源码树里该 vendor 目录可能还不存在 → inherit-product-if-exists。
# ============================================================
$(call inherit-product-if-exists, vendor/huaruian/q20/q20-vendor.mk)

# ============================================================
# Virtual A/B（实测: ro.virtual_ab.enabled=true + LP header flags=virtual_ab_device）
# TODO(T4): 确认 LOS 23 该 mk 的路径/名称仍为 $(SRC_TARGET_DIR)/product/virtual_ab_ota.mk。
# ============================================================
$(call inherit-product, $(SRC_TARGET_DIR)/product/virtual_ab_ota.mk)

# ============================================================
# fstab / init
#   文件名后缀 = ro.hardware（MTK 同一份 fstab，两个候选名内容逐字节相同）。
#
#   实测证据（两条并不一致，因此两份名字都安装，Phase-1 不赌）：
#     ① 静态 DTB / boot cmdline: androidboot.hardware=mt6771
#        (logs/a16-los232/lastboot-capture/dmesg-snap-230830.txt:44)
#     ② 运行时 getprop: ro.hardware=mt8788、ro.boot.hardware=mt8788，
#        且 ueventd 解析的是 /ueventd.mt8788.rc（init 无法用 mt6771 覆盖既有值）
#        (logs/a16-los232/hooks/hook5-logs/loghook/props.final、
#         logs/a16-los232/lastboot-evidence/01-getprop-20261115-215904.txt、
#         dmesg:2741/2760；见 research/phase1/01-device-spec.md §4)
#     → stock ramdisk 同时打包 fstab.mt6771/fstab.mt8788 与
#       init.recovery.mt6771.rc/init.recovery.mt8788.rc（各自 sha256 相同），
#       所以两个名字都装不会冲突；漏装任何一份都可能导致 first-stage mount 找不到 fstab。
#   TODO(设备): 设备在线后 `getprop ro.hardware` + `cat /proc/cmdline` 定案，可删掉多余一份。
# ============================================================
PRODUCT_COPY_FILES += \
    $(DEVICE_PATH)/fstab.mt6771:$(TARGET_COPY_OUT_VENDOR)/etc/fstab.mt6771 \
    $(DEVICE_PATH)/fstab.mt8788:$(TARGET_COPY_OUT_VENDOR)/etc/fstab.mt8788 \
    $(DEVICE_PATH)/fstab.mt6771:$(TARGET_COPY_OUT_RAMDISK)/first_stage_ramdisk/fstab.mt6771 \
    $(DEVICE_PATH)/fstab.mt8788:$(TARGET_COPY_OUT_RAMDISK)/first_stage_ramdisk/fstab.mt8788 \
    $(DEVICE_PATH)/init/init_q20.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/init.q20.rc

# TODO(T4): first-stage mount 读取 fstab 的准确安装位置（/first_stage_ramdisk/ vs ramdisk 根）
# 在 LOS 23 build 系统下的写法需确认；上面按 AOSP init FirstStageMount 的查找顺序
# （/first_stage_ramdisk/fstab.<hw> 优先，其次 /fstab.<hw>）给出，构建时若路径无效需修。

# ============================================================
# 系统属性
#   只放有实测依据的项；来源均为 experiments/a16-los232/avb/stockram/prop.default
#   行号见每行注释。其余属性 TODO。
# ============================================================
PRODUCT_PROPERTY_OVERRIDES += \
    ro.board.platform=mt6771 \
    ro.product.board=tb8788p1_64_bsp \
    ro.opengles.version=196610 \
    ro.hardware.egl=mali \
    ro.sf.lcd_density=240 \
    ro.display.landscape=1 \
    ro.hardware.kmsetkey=trustkernel \
    ro.hardware.gatekeeper=trustkernel

# 上面各项依据:
#   注意：刻意 **不** 覆盖 ro.hardware。stock 的 vendor/build.prop 里也没有 ro.hardware，
#   它由 init 在 first stage 依 androidboot.hardware / DT 决定（运行时 getprop 实测 mt8788，
#   而 boot cmdline 静态值为 mt6771 → 两者不一致，见 research/phase1/01-device-spec.md §4）。
#   本树同时安装 fstab.mt6771 与 fstab.mt8788，故无论 init 解析成哪个都能挂载。
#   TODO(设备): `getprop ro.hardware` + `getprop ro.boot.hardware` 定案后再决定是否显式覆盖。
#   ro.board.platform=mt6771        : prop.default:270
#   ro.product.board=tb8788p1_64_bsp: prop.default:269
#   ro.opengles.version=196610      : prop.default:160/317（0x30002 = GLES 3.2）
#   ro.hardware.egl=mali            : prop.default:318
#   ro.sf.lcd_density=240           : prop.default:309（:237 的 264 被后者覆盖；dmesg:2744 亦见 264→240）
#   ro.display.landscape=1          : prop.default:130
#   ro.hardware.kmsetkey/gatekeeper : prop.default:387-388（TEE=trustkernel）

# ro.vndk.version=30 —— 实测 prop.default:55；T5 结论：A16 仍带 vndk v28–v34 快照，
# 但 stock vendor/build.prop 没有该属性（只有 ro.vendor.build.version.sdk=30），
# 设备树必须显式提供，否则 vendor 侧 linker namespace 找不到 v30 快照。
# TODO(T5-构建验证): 关键仍是构建是否产出 vndk.v30 快照；建议配合
# PRODUCT_EXTRA_VNDK_VERSIONS := 30，待 LOS 23 构建树实测后定稿。
PRODUCT_PROPERTY_OVERRIDES += ro.vndk.version=30

# ============================================================
# PRODUCT_PACKAGES
#   Phase-1 刻意留空：HAL/service 包名必须来自 T3 的 vendor manifest 清单，
#   现在凭空写包名会直接让构建失败。TODO(T3): 按 HAL 清单补全。
# ============================================================
PRODUCT_PACKAGES +=

# TODO(T3): 音频/相机/传感器/网络等 vendor 配置 xml（PRODUCT_COPY_FILES 到 vendor/etc）；
#           本树 configs/ 目录目前只有占位说明。

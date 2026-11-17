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
#   文件名后缀 = ro.hardware = mt6771
#   实测: logs/a16-los232/lastboot-capture/dmesg-snap-230830.txt:44
#         Kernel command line: ... androidboot.hardware=mt6771
#   stock ramdisk 里同时打包了 fstab.mt6771 与 fstab.mt8788 两份（字节相同），
#   这是 MTK 打包习惯；init 只按 ro.hardware 查找，故本树只提供 mt6771 一份。
# ============================================================
PRODUCT_COPY_FILES += \
    $(DEVICE_PATH)/fstab.mt6771:$(TARGET_COPY_OUT_VENDOR)/etc/fstab.mt6771 \
    $(DEVICE_PATH)/fstab.mt6771:$(TARGET_COPY_OUT_RAMDISK)/first_stage_ramdisk/fstab.mt6771 \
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
    ro.hardware=mt6771 \
    ro.board.platform=mt6771 \
    ro.product.board=tb8788p1_64_bsp \
    ro.opengles.version=196610 \
    ro.hardware.egl=mali \
    ro.sf.lcd_density=240 \
    ro.display.landscape=1 \
    ro.hardware.kmsetkey=trustkernel \
    ro.hardware.gatekeeper=trustkernel

# 上面各项依据:
#   ro.hardware=mt6771              : dmesg:44 androidboot.hardware=mt6771（bootloader 传入，此处显式兜底）
#   ro.board.platform=mt6771        : prop.default:270
#   ro.product.board=tb8788p1_64_bsp: prop.default:269
#   ro.opengles.version=196610      : prop.default:160/317（0x30002 = GLES 3.2）
#   ro.hardware.egl=mali            : prop.default:318
#   ro.sf.lcd_density=240           : prop.default:309（:237 的 264 被后者覆盖；dmesg:2744 亦见 264→240）
#   ro.display.landscape=1          : prop.default:130
#   ro.hardware.kmsetkey/gatekeeper : prop.default:387-388（TEE=trustkernel）

# ro.vndk.version=30 —— 实测 prop.default:55，但属 A11 vendor 兼容范畴，
# A16 平台下的正确表达方式待 T5 结论，Phase-1 不写死（TODO(T5)）。

# ============================================================
# PRODUCT_PACKAGES
#   Phase-1 刻意留空：HAL/service 包名必须来自 T3 的 vendor manifest 清单，
#   现在凭空写包名会直接让构建失败。TODO(T3): 按 HAL 清单补全。
# ============================================================
PRODUCT_PACKAGES +=

# TODO(T3): 音频/相机/传感器/网络等 vendor 配置 xml（PRODUCT_COPY_FILES 到 vendor/etc）；
#           本树 configs/ 目录目前只有占位说明。

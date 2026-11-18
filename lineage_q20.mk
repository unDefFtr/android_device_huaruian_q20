#
# Copyright (C) 2026 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#
# Q20 (HuaRuiAn) product definition — Phase-1 minimal skeleton.
#
# 证据来源说明见同目录 README.md「数据来源表」。
# 产品身份取实测值（prop.default）:
#   ro.product.vendor.brand=YCXQ / .manufacturer=HuaRuiAn / .model=Q20 / .device=Q20
#   来源: experiments/a16-los232/avb/stockram/prop.default:285-289
#

# AOSP 基础产品配置（framework/SystemUI/Settings 等核心包来源）。
# 缺失这两行时 m droid 也能“成功”，但产出的 system 镜像只有 ~241 MB（无 framework.jar/
# SystemUI/Settings），不是可启动镜像 —— P1 第二轮构建实际踩到（§11.2）。
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)

# 平板形态：prop.default:477 ro.build.characteristics=tablet（1920x1200 面板，见 README）
# → 继承 common_full_tablet.mk（不是 common_full_phone.mk）
$(call inherit-product, device/huaruian/q20/device.mk)
$(call inherit-product, vendor/lineage/config/common_full_tablet.mk)

# P1 workaround W-P1-1: external/chromium-webview's prebuilt APK is stored as a
# git-lfs pointer in this checkout (oid 94f90645…, 262,126,660 B) and no reachable
# LFS endpoint (GitHub LineageOS fork / googlesource / USTC) serves that object.
# Excluding the module keeps the image buildable; WebView runtime is NOT part of
# P1 acceptance (see P1_BUILD_REPORT §11.2). Remove this line once the APK is fetched.
PRODUCT_PACKAGES := $(filter-out webview,$(PRODUCT_PACKAGES))

PRODUCT_NAME := lineage_q20
PRODUCT_DEVICE := q20
PRODUCT_BRAND := YCXQ
PRODUCT_MODEL := Q20
PRODUCT_MANUFACTURER := HuaRuiAn

# 设备首次上市 API 级别 = 30（实测: stock ro.build.version.sdk=30，prop.default:99）
PRODUCT_SHIPPING_API_LEVEL := 30

# 动态分区 / super 分区（实测: ro.boot.dynamic_partitions=true prop.default:263，
# super 分区存在且 6442450944 B，见 GPT/lpdump 证据）
PRODUCT_USE_DYNAMIC_PARTITIONS := true
# build/make/core/main.mk:921 要求动态分区设备同时置 PRODUCT_USE_DYNAMIC_PARTITION_SIZE=true
# （两者是不同的变量：前者控制 super group 配置，后者控制逐分区镜像构建/尺寸校验）
PRODUCT_USE_DYNAMIC_PARTITION_SIZE := true
PRODUCT_BUILD_SUPER_PARTITION := true

# 显式声明产品形态，与 ro.build.characteristics=tablet 一致
PRODUCT_CHARACTERISTICS := tablet

# b2（stock A11 vendor）需要 VNDK 30：A16 build/make 仍支持
# PRODUCT_EXTRA_VNDK_VERSIONS（build/make/core/board_config.mk:check_vndk_version），
# 但 LOS 23.2 manifest 只有 prebuilts/vndk/v31…v35，没有 v30。
# 这里显式声明 30，并把 AOSP android-12.0.0_r1 的 v30 快照放在
# prebuilts/vndk/v30（fetch 命令见 work/p1/README.vndk30.md，未进 manifest）。
# 证据：产物 system/apex/com.android.vndk.v30.apex + ro.vndk.version=30。
PRODUCT_EXTRA_VNDK_VERSIONS := 30

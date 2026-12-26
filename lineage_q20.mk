#
# Copyright (C) 2026 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#
# Q20 (HuaRuiAn) tablet with the Android 11 vendor ABI.
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)

# 平板形态：prop.default:477 ro.build.characteristics=tablet（1920x1200 面板，见 README）
# → 继承 common_full_tablet.mk（不是 common_full_phone.mk）
$(call inherit-product, device/huaruian/q20/device.mk)
$(call inherit-product, vendor/lineage/config/common_full_tablet.mk)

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

# AOSP VNDK 30 snapshot pinned alongside the platform.
PRODUCT_EXTRA_VNDK_VERSIONS := 30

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

# TODO(T5): ro.vndk.version=30 的 A11 vendor 在 A16 平台下的 VNDK 处理
# （A16 已无 VNDK；可能需要 PRODUCT_EXTRA_VNDK_VERSIONS 或 LLNDK 兼容层），
# 由 compat 代理结论确定后在此补 PRODUCT_* 变量。

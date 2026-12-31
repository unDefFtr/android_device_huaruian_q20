# Copyright (C) 2026 The LineageOS Project
# SPDX-License-Identifier: Apache-2.0

DEVICE_PATH := device/huaruian/q20
PRODUCT_SOONG_NAMESPACES += $(DEVICE_PATH)
PRODUCT_PACKAGE_OVERLAYS += $(DEVICE_PATH)/overlay
$(call inherit-product, $(SRC_TARGET_DIR)/product/virtual_ab_ota.mk)

PRODUCT_PACKAGES_DEBUG += q20-software-keymint

# Opt in only after prepare_vendor.py has verified the private OEM image.
ifeq ($(TARGET_BUILD_VARIANT),userdebug)
ifneq ($(wildcard $(DEVICE_PATH)/prebuilts/oem-vendor/fstab),)
PRODUCT_COPY_FILES += $(foreach f,fstab init.rc manifest.xml keymaster.rc attestation.xml,\
    $(DEVICE_PATH)/prebuilts/oem-vendor/$(f):$(TARGET_COPY_OUT_SYSTEM)/etc/q20-vendor/$(f))
PRODUCT_SYSTEM_PROPERTIES += ro.vendor.camera.sub.orientation=270
endif
endif

PRODUCT_PACKAGES += \
    q20_vendor_manifest \
    q20_odm_manifest_dsds \
    q20_odm_manifest_qsqs \
    q20_odm_manifest_ss \
    q20_odm_manifest_tsts

# Boot cmdline names mt6771; Android reports mt8788. Install both aliases.
PRODUCT_COPY_FILES += \
    $(DEVICE_PATH)/fstab.mt6771:$(TARGET_COPY_OUT_VENDOR)/etc/fstab.mt6771 \
    $(DEVICE_PATH)/fstab.mt6771:$(TARGET_COPY_OUT_VENDOR)/etc/fstab.mt8788 \
    $(DEVICE_PATH)/fstab.mt6771:$(TARGET_COPY_OUT_RAMDISK)/first_stage_ramdisk/fstab.mt6771 \
    $(DEVICE_PATH)/fstab.mt6771:$(TARGET_COPY_OUT_RAMDISK)/first_stage_ramdisk/fstab.mt8788 \
    $(DEVICE_PATH)/configs/skip_mount.cfg:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/init/config/skip_mount.cfg \
    $(DEVICE_PATH)/init/q20-dsu-keymint.rc:$(TARGET_COPY_OUT_SYSTEM)/etc/init/q20-dsu-keymint.rc

PRODUCT_PROPERTY_OVERRIDES += \
    ro.board.platform=mt6771 \
    ro.product.board=tb8788p1_64_bsp \
    ro.opengles.version=196610 \
    ro.hardware.egl=mali \
    ro.sf.lcd_density=240 \
    ro.display.landscape=1 \
    ro.hardware.kmsetkey=trustkernel \
    ro.hardware.gatekeeper=trustkernel \
    ro.vndk.version=30

# Keep the rear HAL default and the vendor's tablet identity.
PRODUCT_VENDOR_PROPERTIES += ro.vendor.camera.sub.orientation=270
PRODUCT_SYSTEM_PROPERTIES += ro.product.property_source_order=vendor,odm,product,system_ext,system

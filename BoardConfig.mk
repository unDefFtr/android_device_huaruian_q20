#
# Copyright (C) 2026 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#
# BoardConfig.mk — Q20 (HuaRuiAn) — MediaTek MT8788 (mt6771 family, board tb8788p1_64_bsp)
#
# Phase-1 骨架。本文件所有数值的取值原则：
#   1) 有实测来源 → 行尾注释写明来源文件/偏移（证据总表见 README.md）；
#   2) 无实测 → TODO(原因) - 需要什么，不填猜测值。
#
# !!! 本文件不得出现任何 AVB 私钥路径或内容 !!!
#   签名密钥由构建环境变量 Q20_AVB_KEY 提供（用法见 README.md）。
#   Phase-1 用自签 key 是【开发用】；正式配置里“禁用 AVB / 关闭 verification”是禁止项。
#

DEVICE_PATH := device/huaruian/q20

# ============================================================
# 架构 / 平台
# ============================================================
TARGET_ARCH := arm64
TARGET_ARCH_VARIANT := armv8-a
TARGET_CPU_ABI := arm64-v8a
TARGET_CPU_ABI2 :=
# 推断: MT8788 = 4x Cortex-A73 + 4x Cortex-A53。
# 实测 dmesg: Boot CPU: AArch64 Processor [410fd034]（0xd03 = Cortex-A53），
#   sched-energy CPU0-3 capacity 604 / CPU4-7 capacity 1024
#   来源: logs/a16-los232/lastboot-capture/dmesg-snap-230830.txt:3,79-86
TARGET_CPU_VARIANT := cortex-a73
TARGET_CPU_VARIANT_RUNTIME := cortex-a73

TARGET_2ND_ARCH := arm
TARGET_2ND_ARCH_VARIANT := armv8-a
TARGET_2ND_CPU_ABI := armeabi-v7a
TARGET_2ND_CPU_ABI2 := armeabi
TARGET_2ND_CPU_VARIANT := cortex-a53
TARGET_2ND_CPU_VARIANT_RUNTIME := cortex-a53

# 实测: prop.default:269-270 ro.product.board=tb8788p1_64_bsp / ro.board.platform=mt6771
TARGET_BOARD_PLATFORM := mt6771
TARGET_BOOTLOADER_BOARD_NAME := tb8788p1_64_bsp

# 分区镜像输出目录（AOSP 要求显式声明；本机构建 vendor/product 镜像，b2 阶段
# 只刷 system/product，但构建仍产出 vendor.img 用于自检）
# 只有 system/vendor/product 三个逻辑分区（stock super 实测只有这三个，无 system_ext/odm/
# vendor_dlkm/odm_dlkm 分区）。因此不设置这些 TARGET_COPY_OUT_*，让它们保持 AOSP 默认
# （system_ext 归入 system/system_ext），否则 board_config.mk 会要求对应 *IMAGE_FILE_SYSTEM_TYPE。
TARGET_COPY_OUT_SYSTEM := system
TARGET_COPY_OUT_VENDOR := vendor
TARGET_COPY_OUT_PRODUCT := product

TARGET_SUPPORTS_64_BIT_APPS := true

# ============================================================
# Boot image（全部实测：解析 backups/boot_a.img / boot_b.img header v2）
#   magic ANDROID! / header_version=2 / page_size=2048
#   kernel  addr 0x40080000 size 9671351   (gzip: 1f 8b at file offset 2048)
#   ramdisk addr 0x55000000 size 9226204   (gzip at file offset 9674752)
#   tags    addr 0x54000000
#   dtb     addr 0x54000000 size 110844    (dtbo 表，magic d7b7ab1e，1 entry；见下)
#   => base=0x40000000, kernel_off=0x00080000, ramdisk_off=0x15000000,
#      tags_off=0x14000000, dtb_off=0x14000000
#   boot_b header 一致（kernel/ramdisk 各差 1 字节，属正常签名/打包差异）
# ============================================================
BOARD_BOOT_HEADER_VERSION := 2
BOARD_KERNEL_PAGESIZE := 2048
BOARD_KERNEL_BASE := 0x40000000
BOARD_KERNEL_OFFSET := 0x00080000
BOARD_RAMDISK_OFFSET := 0x15000000
BOARD_TAGS_OFFSET := 0x14000000
BOARD_DTB_OFFSET := 0x14000000

# 实测 stock cmdline = "bootopt=64S3,32N2,64N2 buildvariant=user"
# buildvariant 由构建系统按 TARGET_BUILD_VARIANT 追加，禁止在这里硬编码 user。
# TODO(T4): 确认 LOS 23 构建是否自动追加 buildvariant（stock 是 MTK 构建系统追加的）。
BOARD_KERNEL_CMDLINE := bootopt=64S3,32N2,64N2

# ---- Kernel 策略：Phase-1 用 prebuilt ----
# 为什么不用源码 kernel：
#   1) 该机型 stock kernel = 4.14.186（实测 dmesg:2），而 A16/LOS23 对 kernel 的
#      最低要求（BPF/cgroup/uid_sys_stats/dm-user 等）需要 backport 集合，T5 尚未定稿；
#   2) stock 的 vendor 侧内核模块（md1img_a 等）与 4.14.186 ABI 绑定，换源码 kernel
#      必须同步重编译模块，Phase-1 无此条件；
#   3) 目前没有已验证可用于 LOS 23 的该平台 kernel 源码树（T4 上游调研中）。
# 注意：prebuilt kernel 仍需通过 A16 vendor 需求验证（见 T5 结论），此处只保证 boot 镜像结构自洽。
TARGET_PREBUILT_KERNEL := $(DEVICE_PATH)/prebuilts/Image.gz

# dtbo 分区：stock dtbo_a.img 实测为 dtbo 表（magic d7b7ab1e, version 0,
# 1 entry, FDT size 46457），分区 8 MiB（GPT）。
BOARD_PREBUILT_DTBOIMAGE := $(DEVICE_PATH)/prebuilts/dtbo.img

# boot.img 里的 dtb 槽位：stock 实测装的是「1 entry 的 dtbo 表」（entry size 110780 B，
# FDT 而非裸 DTB）。AOSP mkbootimg --dtb 应喂入什么形态、是否与 BOARD_PREBUILT_DTBOIMAGE
# 复用同一文件，需真机构建验证 → TODO(T2/T4)。
# BOARD_PREBUILT_DTBIMAGE_DIR 未设置：MTK 的 dtb 装配方式（单 dtbo 表 vs 多 dtb 目录）未证实。

# ============================================================
# 分区尺寸（GPT 实测，扇区=4096B；来源 backups/gpt_primary.bin，见 README 证据表）
#   注: device-info.txt §三 的分区列表与 GPT 逐项一致（已复核）
# ============================================================
BOARD_BOOTIMAGE_PARTITION_SIZE := 33554432          # boot_a/_b 0x2000000
BOARD_DTBOIMG_PARTITION_SIZE := 8388608             # dtbo_a/_b 0x800000
BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE := 67108864   # vendor_boot_a/_b 0x4000000
BOARD_METADATAIMAGE_PARTITION_SIZE := 33554432      # metadata 0x2000000
# 说明: stock vendor_boot_a.img 实测 64 MiB 全为 0x00（无 VNDRBOOT magic），
# 本树用 boot header v2（kernel/ramdisk/dtb 都在 boot.img），故不产出 vendor_boot.img，
# 也不把 vendor_boot 放进 AB_OTA_PARTITIONS。
# TODO(T2/T4): 若 LOS 23 构建系统因声明该尺寸而强制生成 vendor_boot.img，需要复核此变量是否应注释掉。

# ============================================================
# A/B + Virtual A/B
# 实测: prop.default:272 ro.build.ab_update=true, :300 ro.virtual_ab.enabled=true,
#       GPT 有 _a/_b 成对分区 + metadata 32 MiB；
#       lpdump: super LP header flags=virtual_ab_device(0x1)，且 super 内只有 *_a 逻辑分区
#       + product_a-cow/vendor_a-cow/system_a-cow（Virtual A/B 快照），没有 *_b 逻辑分区。
# ============================================================
AB_OTA_UPDATER := true
AB_OTA_PARTITIONS := \
    boot \
    dtbo \
    product \
    system \
    vbmeta \
    vbmeta_system \
    vbmeta_vendor \
    vendor

# /metadata 分区供 Virtual A/B 使用（GPT 实测 metadata = 33554432 B）
BOARD_USES_METADATA_PARTITION := true

# 无独立 recovery 分区（GPT 53 项里没有 recovery；stock cmdline 带
# androidboot.force_normal_boot=1，ramdisk 内带 init.recovery.mt6771.rc）。
#
# 但 **A/B 设备不能设 BOARD_USES_RECOVERY_AS_BOOT**：AOSP 里该变量为 true 时
# build/make/core/board_config.mk:463 会把 BUILDING_BOOT_IMAGE 置空（boot.img 不产出，
# 改为 recovery-as-boot），与 AB_OTA_UPDATER/AB_OTA_PARTITIONS 里的 boot 冲突。
# A/B 设备的 recovery 本来就在 boot ramdisk 内、由 force_normal_boot 选择，
# 因此这里保持未设置（Lead 依据 build/make/core/board_config.mk 实测修正）。

# ============================================================
# 动态分区 / super
# 实测来源: backups/super.img 纯 python 解析 LP metadata(v10.2) + lpdump
#   super 分区       : 6442450944 B (GPT, 亦 = LP block device size)
#   first_logical_sector: 2048 (512B 单位)
#   group main_a max : 6440353792 B
#   base 逻辑分区（-cow 不计）:
#     system_a  3636728 sectors x 512 = 1862004736 B
#     vendor_a   814232 sectors x 512 =  416886784 B
#     product_a  806832 sectors x 512 =  413097984 B
#   *-cow 快照设备: system_a-cow/vendor_a-cow/product_a-cow，属 OTA 快照，不计入分区尺寸
#   校验工具: tools/check_config.py（容差 0）
# ============================================================
BOARD_SUPER_PARTITION_SIZE := 6442450944
BOARD_SUPER_PARTITION_GROUPS := main
BOARD_MAIN_PARTITION_LIST := system vendor product
BOARD_MAIN_SIZE := 6440353792

# AOSP 动态分区镜像尺寸变量名是 BOARD_<PART>IMAGE_PARTITION_SIZE
# （见 build/make/core/board_config.mk:68-92 / config.mk:985+；旧写法 BOARD_SYSTEM_PARTITION_SIZE
#  build 系统不认，Lead 已按实测源码改正）。
BOARD_SYSTEMIMAGE_PARTITION_SIZE := 1862004736
BOARD_VENDORIMAGE_PARTITION_SIZE := 416886784
BOARD_PRODUCTIMAGE_PARTITION_SIZE := 413097984

# 逻辑分区文件系统：stock 三个基座实测均 ext4（dumpe2fs -h；无 metadata_csum）
BOARD_SYSTEMIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_VENDORIMAGE_FILE_SYSTEM_TYPE := ext4
BOARD_PRODUCTIMAGE_FILE_SYSTEM_TYPE := ext4

# TODO(T2/T4): 上面 3 个 BOARD_<P>_PARTITION_SIZE 取的是 LP 虚拟分区大小
# （AVB data + hash tree + FEC + 4 KiB 对齐后的值），作为构建上限是安全的；
# 待确认 LOS 23 的 lpmake/OTA 是否按「单槽 VAB」还是「A/B 双槽」生成 super，
# 若为双槽需要把 BOARD_MAIN_SIZE 调成能容纳两份的超集（当前 super 实测只有单槽）。

# ============================================================
# AVB
# 实测（avbtool info_image + 自写解析）:
#   vbmeta_a: 算法 SHA256_RSA2048(type=1), flags=0, rollback_index=0, rloc=0,
#             public key sha1 cdbb77177f731920bbe0a0f94f84d9038ae0617d
#             chain: vbmeta_system(loc 2) / vbmeta_vendor(loc 4) / boot(loc 3)
#   vbmeta_system_a: 覆盖 product + system（hashtree descriptors）
#   vbmeta_vendor_a: 覆盖 vendor
# 签名 key 一律由环境变量提供，仓库内不落任何私钥文件或路径。
# ============================================================
BOARD_AVB_ENABLE := true
BOARD_AVB_ALGORITHM := SHA256_RSA2048
BOARD_AVB_KEY_PATH := $(Q20_AVB_KEY)

BOARD_AVB_VBMETA_SYSTEM := system product
BOARD_AVB_VBMETA_SYSTEM_ALGORITHM := SHA256_RSA2048
BOARD_AVB_VBMETA_SYSTEM_KEY_PATH := $(Q20_AVB_KEY)
BOARD_AVB_VBMETA_SYSTEM_ROLLBACK_INDEX := 0
BOARD_AVB_VBMETA_SYSTEM_ROLLBACK_INDEX_LOCATION := 2

BOARD_AVB_VBMETA_VENDOR := vendor
BOARD_AVB_VBMETA_VENDOR_ALGORITHM := SHA256_RSA2048
BOARD_AVB_VBMETA_VENDOR_KEY_PATH := $(Q20_AVB_KEY)
BOARD_AVB_VBMETA_VENDOR_ROLLBACK_INDEX := 0
BOARD_AVB_VBMETA_VENDOR_ROLLBACK_INDEX_LOCATION := 4

BOARD_AVB_BOOT_ROLLBACK_INDEX := 0
BOARD_AVB_BOOT_ROLLBACK_INDEX_LOCATION := 3
# boot 必须是 chained partition（stock: root→boot loc3）；AOSP 只有定义了
# BOARD_AVB_BOOT_KEY_PATH 才把 boot 变成 chain，否则 boot 的 descriptor 直接进 root、
# footer 不签名，与 stock 结构不同（build/make/core/Makefile:4944-4947/5004）。
# 来源: research/phase1/evidence/bootchain/avb/{vbmeta_a.txt,boot_a.txt}；
#       离线演练 work/p1/avb/test/（6 stages PASS，逐级 verify 退出 0）。
Q20_AVB_BOOT_KEY ?= $(Q20_AVB_KEY)
BOARD_AVB_BOOT_KEY_PATH := $(Q20_AVB_BOOT_KEY)
BOARD_AVB_BOOT_ALGORITHM := SHA256_RSA2048

# root vbmeta rollback index（stock 实测 0；release/OTA 需改为安全补丁时间戳）
BOARD_AVB_ROLLBACK_INDEX := 0
# 注意：不要设 BOARD_AVB_SYSTEM/PRODUCT/VENDOR_KEY_PATH —— 它们已分别列在
# BOARD_AVB_VBMETA_SYSTEM/_VENDOR 里，再设会触发 "Chaining partition ... not supported"；
# 且 stock 这三个分区的 footer 是 Algorithm NONE（权威 signed descriptor 在子 vbmeta 里）。

# [必补] 空值守卫：Q20_AVB_KEY 未设置时 AOSP 会静默回退 RSA4096 testkey 且不报错
# （build/make/core/Makefile:4712-4722），导致算法/根 key 与 stock 不符。
ifeq ($(strip $(Q20_AVB_KEY)),)
$(error Q20_AVB_KEY is not set: P1 AVB signing requires the AOSP testkey_rsa2048.pem (public sha1 cdbb7717...) or a dedicated dev key; see work/p1/avb/README.md)
endif

# Phase-1 开发构建用同一个自签 key 签全部 vbmeta（stock 是 3 把不同 key）。
# → 刷机时必须同时刷 vbmeta/vbmeta_system/vbmeta_vendor，否则链式校验失败。
# TODO(T4): 确认 LOS 23 对 chain partition key 变量的要求。

# ============================================================
# 文件系统 / 其他
# 实测: stock fstab 对 /system /vendor /product /data 等使用 ext4
# ============================================================
TARGET_USERIMAGES_USE_EXT4 := true

# boot 镜像 ramdisk 内的 first-stage fstab（ro.hardware=mt6771，实测见 README）
TARGET_RECOVERY_FSTAB := $(DEVICE_PATH)/fstab.mt6771

# TODO(T5): SELinux —— A11 预编译 vendor sepolicy 与 A16 平台策略的兼容方案
# （mapping/30.0.cil、BOARD_SEPOLICY_DIRS 等）由 compat 代理结论给出后补。

# TODO(T2): BOARD_FLASH_BLOCK_SIZE / UFS erase block 未实测，Phase-1 不设。
# TODO(T1/T2): UFS 逻辑单元与 preloader 槽位（boot1/boot2）不进 GPT，设备树侧无需变量。

# b2 保留 stock vendor 分区（本轮不重建、不刷写 vendor）：产物里的 vendor/ 只有
# 片段、没有 device manifest，checkvintf 无法通过。设备树显式声明跳过该构建期检查。
# TODO(P2/b1): 一旦 vendor 由源码重建，删除此行并恢复 checkvintf。
Q20_SKIP_VENDOR_VINTF_CHECK := true

# device/huaruian/q20 — Q20 (HuaRuiAn) LineageOS 23 / Android 16 设备树（Phase-1 骨架）

本仓库是 **Phase-1 最小、自洽、可静态校验**的设备树骨架，不是可立即出包的完整设备树。

- 目标设备：HuaRuiAn **Q20**，MediaTek **MT8788**（MT6771 家族，board `tb8788p1_64_bsp`）
- 平台目标：LineageOS 23（Android 16）—— 但 **Phase-1 不做真机构建**，只保证配置与镜像实测一致
- 数据来源：全部来自 `backups/` 下只读镜像的一手解析 + `experiments/` 里 stock ramdisk 提取物，
  外加 `logs/` 里一次已启动系统的 dmesg 快照（kernel cmdline / 显示参数）
- **每个数值要么有实测来源（见下表），要么标 `TODO(原因) - 需要什么`。没有猜测值。**

> ⚠️ 本仓库**不包含**：AVB 私钥、`hwparam.json`、MEID / SoC ID、任何设备唯一标识。
> AVB 签名 key 通过构建环境变量 `Q20_AVB_KEY` 提供（见下文「构建前置条件」）。
> **正式配置里「禁用 AVB / 关闭 verification」是禁止项**；Phase-1 用自签 key 只是开发路径，
> 且必须同时刷 `vbmeta`/`vbmeta_system`/`vbmeta_vendor` 三张表。

---

## 1. 仓库结构

```
device/huaruian/q20/
├── AndroidProducts.mk          # 产品入口 + lunch choices
├── lineage_q20.mk              # PRODUCT_* 定义（继承 device.mk + common_full_tablet.mk）
├── BoardConfig.mk              # 板级配置：boot image / 分区 / A-B / super / AVB
├── device.mk                   # PRODUCT_COPY_FILES / PRODUCT_PROPERTY_OVERRIDES
├── fstab.mt6771                # first-stage / vendor fstab（基线=stock，改动逐条注释）
├── init/init_q20.rc            # init 占位（刻意留空，见文件内 TODO）
├── configs/README.md           # vendor 侧配置占位说明（当前不放配置）
├── prebuilts/README.md         # prebuilt kernel/dtbo 的提取命令（二进制不入库）
├── extract-files.sh            # LineageOS extract-utils 调用骨架（TODO(T4-confirm)）
├── setup-makefiles.sh          # 同上
├── tools/
│   ├── check_config.py         # ★ 静态校验器（python3 标准库，无外部依赖）
│   └── snapshots/              # 由 check_config.py --write-snapshots 生成的实测快照
│       ├── gpt.json
│       ├── super_layout.json
│       └── avb.json
├── .gitignore
└── README.md
```

**不在本仓库**：`proprietary-files.txt` —— 由 T3（vendor 代理）产出，属另一条工作流；
本仓库默认**不提交**它（若它出现在工作区，`git status` 会显示为 untracked，这是预期的）。
`vendor/huaruian/q20/`（blob 输出目录）同理不入库，由 `extract-files.sh` 生成。

---

## 2. 数据来源表（每个关键值 → 证据）

所有路径相对 workspace 根 `${Q20_WORKSPACE}`。
置信度：**实测** = 直接读镜像/二进制；**推断** = 实测 + 已知 AOSP/MTK 行为；**TODO** = 无证据。

### 2.1 设备身份 / 系统属性

| 值 | 取值 | 来源 | 置信度 |
|---|---|---|---|
| brand | `YCXQ` | `experiments/a16-los232/avb/stockram/prop.default:285` (`ro.product.vendor.brand`) | 实测 |
| manufacturer | `HuaRuiAn` | `prop.default:287` (`ro.product.vendor.manufacturer`) | 实测 |
| model / device | `Q20` / `Q20` | `prop.default:288,286`；产品名用 `q20` | 实测 |
| board / platform | `tb8788p1_64_bsp` / `mt6771` | `prop.default:269,270` | 实测 |
| 原厂系统 | Android 11 / SDK 30 / VNDK 30 | `prop.default:99,104,55` | 实测 |
| characteristics | `tablet` | `prop.default:477` → 继承 `common_full_tablet.mk` | 实测 |
| `ro.hardware` | `mt6771` | `logs/a16-los232/lastboot-capture/dmesg-snap-230830.txt:44` `androidboot.hardware=mt6771`（bootloader 传的 kernel cmdline） | 实测 |
| density | 240 | `prop.default:309`（`ro.sf.lcd_density` 出现两次 264→240，后者生效；dmesg:2744 亦见覆盖） | 实测 |
| 分辨率 / 面板 | 1200×1920（竖屏坐标）/ `g10_zj_hra_hx83102e_boe_wuxganl_ips_101` | dmesg:2421 `himax_parse_dt:display-coords`、dmesg:237 LCM 名 | 实测 |
| `ro.display.landscape` | 1 | `prop.default:130` | 实测 |
| GLES / EGL | `ro.opengles.version=196610`(3.2) / `ro.hardware.egl=mali` | `prop.default:160,318` | 实测 |
| TEE | trustkernel（kmsetkey/gatekeeper） | `prop.default:387,388` | 实测 |
| kernel | 4.14.186（clang 11，2025-01-15） | dmesg:2 | 实测 |
| RAM | ~6 GiB（6156132K total） | dmesg:50 | 实测 |

### 2.2 Boot image（`backups/boot_a.img` 头部逐字段解析；`boot_b` 一致）

| 值 | 实测值 | 备注 |
|---|---|---|
| magic / header_version | `ANDROID!` / **2** | header_size=1660 |
| page_size | **2048** | |
| kernel | size 9671351，addr **0x40080000**，file off 2048 | 内容 gzip（`1f 8b`） |
| ramdisk | size 9226204，addr **0x55000000**，file off 9674752 | gzip |
| tags_addr | **0x54000000** | |
| dtb | size 110844，addr **0x54000000**，file off 18900992 | **是 1-entry dtbo 表**（magic `d7b7ab1e`, version 0, FDT 110780 B），不是裸 DTB |
| second | size 0 | |
| cmdline | `bootopt=64S3,32N2,64N2 buildvariant=user` | buildvariant 由构建系统追加，**不写死** |
| os_version | 369099100 = A11.0.0 / 2021-12 | |

→ BoardConfig：`BOARD_KERNEL_BASE=0x40000000`、`BOARD_KERNEL_OFFSET=0x00080000`、
`BOARD_RAMDISK_OFFSET=0x15000000`、`BOARD_TAGS_OFFSET=0x14000000`、
`BOARD_DTB_OFFSET=0x14000000`、`BOARD_KERNEL_PAGESIZE=2048`、`BOARD_BOOT_HEADER_VERSION=2`
（addr − base 换算，全部自己算过，非照抄）。

### 2.3 分区表（`backups/gpt_primary.bin` 实测）

- GPT 头在文件偏移 **4096**，`current_lba=1` → **逻辑扇区 4096 B**（不是 512 B；已用
  `boot_para` first_lba=8 → 0x8000、大小 1 MiB 与 `device-info.txt` 交叉验证）。
- 53 个分区，主/备分区项 CRC 均 `0x66E4D6E6`，header CRC `0x191D0D6`（脚本内校验通过）。
- 设备树用到的尺寸（字节，覆盖 `device-info.txt §三` 的值）：

| 分区 | 大小 (B) | 大小 (hex) |
|---|---|---|
| boot_a/_b | 33554432 | 0x2000000 |
| vendor_boot_a/_b | 67108864 | 0x4000000 |
| dtbo_a/_b | 8388608 | 0x800000 |
| metadata | 33554432 | 0x2000000 |
| vbmeta_a/_b | 8388608 | 0x800000 |
| vbmeta_system_a/_b | 8388608 | 0x800000 |
| vbmeta_vendor_a | 11534336 | 0xB00000（**b 槽只有 8 MiB**，两槽不一致，实测） |
| tee_a / tee_b | 5242880 / 6291456 | 两槽不一致 |
| super | 6442450944 | 0x180000000 |
| userdata | 120474009600 | 0x1C0CCF8000 |

> 注意：`vendor_boot_a.img` 实测 **64 MiB 全 0x00**（无 `VNDRBOOT` magic），本树按
> boot header v2 出包，不使用 vendor_boot（详见 BoardConfig 注释）。

### 2.4 动态分区 / super（`backups/super.img` 纯 python 解析 LP metadata v10.2）

| 值 | 实测 | 备注 |
|---|---|---|
| LP version | 10.2 | header flags = 1 (`virtual_ab_device`) |
| block device | `super`, size 6442450944, first_logical_sector 2048, alignment 4096 | 与 GPT super 一致 |
| group | `default`(0)、**`main_a` max 6440353792**、`cow`(0) | |
| 逻辑分区（base） | `product_a` 806832 sectors = **413097984 B**；`vendor_a` 814232 = **416886784 B**；`system_a` 3636728 = **1862004736 B** | 每个 extent 明细见 `tools/snapshots/super_layout.json` |
| 快照设备 | `product_a-cow` / `vendor_a-cow` / `system_a-cow` | **不计入分区尺寸**（OTA 快照） |
| 属性 | base 分区 `readonly,updated`（attrs=0x5）；cow 分区 attrs=0 | “updated”说明基座可能被 OTA 改过 → vendor blob 可信度需分级（T3） |

→ BoardConfig：`BOARD_SUPER_PARTITION_SIZE=6442450944`、`BOARD_SUPER_PARTITION_GROUPS=main`、
`BOARD_MAIN_PARTITION_LIST=system vendor product`、`BOARD_MAIN_SIZE=6440353792`、
`BOARD_SYSTEM/VENDOR/PRODUCT_PARTITION_SIZE` 取上面 LP 实测字节数。

### 2.5 AVB（`avbtool info_image` + 自写 vbmeta 解析双重复核）

| 项 | 实测 |
|---|---|
| vbmeta_a 算法 | `SHA256_RSA2048`（type=1），flags=0，rollback_index=0 |
| vbmeta_a 公钥 sha1 | `cdbb77177f731920bbe0a0f94f84d9038ae0617d`（**推断**为 AOSP testkey 链） |
| chain partitions | `vbmeta_system` loc **2**、`vbmeta_vendor` loc **4**、`boot` loc **3** |
| vbmeta_system_a 覆盖 | `product` + `system`（hashtree descriptors） |
| vbmeta_vendor_a 覆盖 | `vendor` |

→ BoardConfig 的 `BOARD_AVB_ALGORITHM`、`BOARD_AVB_VBMETA_*`、`*_ROLLBACK_INDEX_LOCATION`
全部按上表配置；key 一律走 `$(Q20_AVB_KEY)`。

---

## 3. check_config.py —— 静态校验器

```bash
cd ${Q20_WORKSPACE}
source work/phase1/env.sh          # 提供 python3
python3 device/huaruian/q20/tools/check_config.py            # 人类可读报告
python3 device/huaruian/q20/tools/check_config.py --json      # 机读
```

它做这些事（**容差 0，任何 FAIL → exit 1**）：

1. 纯 python 解析 `backups/gpt_primary.bin`（自动识别扇区大小、校验 header/entries CRC）
   → 分区名 → 字节大小；
2. 纯 python 解析 `backups/super.img` 的 LP metadata（校验 header/tables sha256）
   → group max_size、逻辑分区大小（extent×512B），`*-cow` 排除；
3. `BoardConfig.mk` 的 `BOARD_*_PARTITION_SIZE` 与 GPT/super 逐个比对；
4. `BOARD_SUPER_PARTITION_SIZE == GPT super`；各 group：`sum(分区) <= group size <= super`；
5. `fstab.*` 每行第一列分区名必须能在 GPT 解析（`logical` 查 super、`slotselect` 允许 `_a`）；
6. `AndroidProducts.mk`/`lineage_q20.mk`/`device.mk`/`BoardConfig.mk` 引用的本树文件存在
   （`prebuilts/` 缺失只 WARN，因为二进制不入库）；
7. `proprietary-files.txt` 若存在：格式（可选 `-` 前缀、`vendor/`/`product/` 前缀）+ 去重；
8. AVB：算法必须是 `SHA256_RSA2048`；`BOARD_AVB*_KEY_PATH` 里出现 `.pem` 字面路径 → **FAIL**；
   chain 的 rollback index location / 覆盖分区集合与实测 vbmeta 对账；
9. `.gitignore` 必需项 + 树内不得有 `.pem`/`.key`/`hwparam.json`。

**没有 `backups/` 时**（例如把本仓库拷进 LOS 源码树）：自动回退到
`tools/snapshots/*.json` 实测快照，仍可自校验。
快照可随时从实测镜像重建：

```bash
source work/phase1/env.sh
python3 device/huaruian/q20/tools/check_config.py --write-snapshots
```

---

## 4. 构建前置条件（Phase-1 之后才谈得上构建）

1. **LineageOS 23 源码树**（android-16 分支），本仓库放到 `device/huaruian/q20/`；
2. **extract-utils**：`tools/extract-utils/`（LineageOS 官方仓库）。`extract-files.sh` /
   `setup-makefiles.sh` 目前是**骨架**，参数形态标 `TODO(T4-confirm)`，不会自己跑；
3. **`Q20_AVB_KEY`**：开发用 AVB 私钥的**绝对路径**，只在构建环境里 export，不写进任何文件：
   ```bash
   export Q20_AVB_KEY="$HOME/keys/q20-dev-avb.pem"   # 示例；不要提交
   ```
   正式配置必须换成正式 key；「禁用 AVB」不是可选项；
4. **prebuilts**：按 `prebuilts/README.md` 从 `backups/` 提取 `Image.gz` / `dtbo.img`
   （只读 `backups/`，只写到 `prebuilts/`）；
5. `proprietary-files.txt`（T3）+ 设备在线或本地镜像目录，才能跑 `extract-files.sh`。

---

## 5. 已知 TODO 清单（按严重度）

### 阻塞构建（没有这些，`mka` 不可能成功）
| # | TODO | 需要什么 |
|---|---|---|
| B1 | **HAL / service 包清单**：`PRODUCT_PACKAGES` 故意为空，凭空写包名会构建失败 | T3 的 vendor manifest/HAL 清单 → 逐个映射成 LOS 包名 |
| B2 | **vendor blobs 与 q20-vendor.mk 不存在** | T3 `proprietary-files.txt` + 设备在线跑 extract-utils |
| B3 | **extract-utils 在 LOS 23 的确切调用方式**（`.py` vs `.sh`、参数） | T4 上游确认；当前脚本探测到入口后直接报错退出（TODO(T4-confirm)） |
| B4 | **kernel 来源**：现在用 `TARGET_PREBUILT_KERNEL`，但 stock 4.14.186 不满足 A16 平台要求 | T5 的「必须 backport 的最小集合」+ 一个可编译的 kernel 源树（T4） |
| B5 | **SELinux**：无 `BOARD_SEPOLICY_DIRS`、无 mapping | T5 的 A11 vendor sepolicy × A16 方案；缺 `mapping/30.0.cil` 类问题 |
| B6 | **first-stage fstab 的安装路径**（`$(TARGET_COPY_OUT_RAMDISK)/first_stage_ramdisk/...` 是否被 LOS 23 接受） | T4 确认 build 系统写法 |

### 影响功能（能出包但功能不完整/有风险）
| # | TODO | 需要什么 |
|---|---|---|
| F1 | **VMDK/AVB key**：Phase-1 用单一自签 key 签全部 vbmeta（stock 是 3 把不同 key）→ 必须同时刷三张 vbmeta | 正式 key 与刷机流程确认 |
| F2 | **super 单槽 VAB vs A/B 双槽**：实测 super 只有 `*_a` 逻辑分区 + cow；LOS 23 的 lpmake/OTA 是否按单槽生成未确认 | T2/T4 |
| F3 | **boot.img 的 dtb 槽位装配**：stock 是 1-entry dtbo 表，mkbootimg 应喂什么形态未证实 | T2/T4 + 真机构建 |
| F4 | **vendor_boot 语义**：GPT 有 64 MiB 但 stock 全 0；若构建系统因声明尺寸强生成需复核 | T2/T4 |
| F5 | **ro.vndk.version=30 / VNDK 在 A16 的存废**：属性未写死，等 T5 | T5 |
| F6 | **display/audio/camera 配置**：`configs/` 为空；面板是 himax hx83102e + LT8911EXB 桥，A16 下 vendor 配置兼容性未知 | T1/T3/T5 |
| F7 | **AB_OTA_PARTITIONS 未含 vendor_boot**（stock 该分区全 0，无内容可更新） | T2 确认 OTA 是否需要该槽 |

### 待设备验证（无设备连接，只能写命令）
| # | TODO | 设备在线时的验证命令 |
|---|---|---|
| D1 | 实际 `ro.hardware` / slot / boot 参数 | `adb shell getprop ro.hardware; adb shell getprop ro.boot.slot_suffix` |
| D2 | 分区表与镜像是否与备份一致 | `adb shell ls -l /dev/block/by-name/ ; adb shell cat /proc/partitions` |
| D3 | AVB 链状态 | `fastboot getvar all`；`adb shell avbctl get-verity`（若可用） |
| D4 | fstab 各 mount 是否真的成功 | `adb shell dmesg | grep -i "fs_mgr\|mount"` |
| D5 | VAB 快照/合并状态 | `adb shell lpdump`；`adb shell snapshotctl dump` |
| D6 | 显示/面板参数确认 | `adb shell wm size; adb shell dumpsys display | grep -i density` |

---

## 6. 校验结果（当前仓库状态）

```
SUMMARY: PASS 36  FAIL 0  WARN 1  SKIP 0  -> OK
```

唯一 WARN 是 `prebuilts/Image.gz`、`prebuilts/dtbo.img` 未入库（预期，见 `prebuilts/README.md`）。
完整报告见 `research/phase1/06-device-tree.md`（Phase-1 证据文档）。

## 7. 与 Phase-1 其它代理的接口

| 需要谁 | 什么 | 用在哪 |
|---|---|---|
| T3 vendor | `proprietary-files.txt`、HAL 清单、super 基座 blob | `device.mk` 的 `PRODUCT_PACKAGES`、extract 流程 |
| T4 upstream | LOS 23 分支/变量规范、extract-utils 调用、对照设备树 | B3/B6、BoardConfig 变量名复核 |
| T5 compat | VNDK/SELinux/APEX/kernel 结论 | B4/B5/F5 |
| T2 boot-chain | super 槽位语义、vbmeta_vendor 11 MiB 解释、boot header 复核 | F2/F3/F4 |
| T1 hw-spec | 面板/触摸/传感器/thermal | F6 |


---

## 8. Lead 复核修正（Phase-1 收尾，2026-11-17）

设备树骨架由 T6 交付后，Lead 结合 T1/T2/T3/T5 的最终结论做了 3 处修正并纳入版本控制：

| # | 改动 | 依据 |
|---|---|---|
| 1 | **新增 `fstab.mt8788`（与 fstab.mt6771 同内容），两份都安装到 `/vendor/etc` 与 `first_stage_ramdisk/`** | 运行时 `getprop` 实测 `ro.hardware=mt8788`/`ro.boot.hardware=mt8788`，而静态 boot cmdline 是 `androidboot.hardware=mt6771`；stock 里两套 fstab/rc 的 sha256 相同。只装一份有 first-stage mount 找不到 fstab 的风险 → 两份都装（`research/phase1/01-device-spec.md` §4）。 |
| 2 | **删除 `PRODUCT_PROPERTY_OVERRIDES` 里的 `ro.hardware=mt6771`**，改由 init 解析；**新增 `ro.vndk.version=30`** | stock `vendor/build.prop` 本身没有 `ro.hardware`（与 init 决定的行为一致），硬覆盖会掩盖真实解析结果；`ro.vndk.version=30` 在 stock 只存在于 ramdisk `prop.default:55`，设备树必须显式提供（`research/phase1/05-compat.md` §5.3）。 |
| 3 | **`proprietary-files.txt`（1541 条，T3 产出）纳入版本控制** | 交付要求；文件首部已注明条目来源为 super 基座，可信度判定见 `research/phase1/03-vendor-hal-blobs.md` §9 与 `02-partition-bootchain.md` §0 第 5 条（AVB hashtree 复核后升级为 stock-verified）。 |

校验器在本轮修改后重跑：`SUMMARY: PASS 36  FAIL 0  WARN 1 SKIP 0 -> OK`（新增的 fstab.mt8788 与属性均被检查覆盖）。

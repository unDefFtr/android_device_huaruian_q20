# HuaRuiAn Q20 · LineageOS 23.2 / Android 16

非官方 `lineage_q20`，目标为 PF135 / YCXQ Q20（MT8788、板型 `tb8788p1_64_bsp`、128 GB UFS、Himax、1200×1920）。基于 Android 11 `Q20_R_UFS_128_WIFI_Himax_V2000_V1.0_user_20250115_1427`，FCM 5、VNDK 30、4.14.186 非 GKI。同名设备不保证兼容。

**D14 是物理 A/B 测试版，不是 DSU，也不是首次安装包。** 使用公开测试签名、软件 KeyMint，不能保护真实凭据。不要重锁。Recovery 和 ROM 分开维护。这里没有刷机命令。

## 源码开发与发行基线

`lineage-23.2` 用于 [D14-S 源码构建与全量 A/B OTA](platform/BUILD.md)。在锁定的 LineageOS 源码根运行 `bash device/huaruian/q20/release/build_d14s.sh "$OEM_BOOT" "$OEM_DTBO" "$OEM_VENDOR" "$NEW_OUTPUT"`。仅适用于已有匹配加密卷的 UFS/Himax 调试机。历史 D14 的设备源码、发行配方和校验清单冻结在 `d14` 标签。比较新旧版本时以设备行为和文件契约为准，不要求重新编译的系统与旧包同哈希。

## 复现 D14

历史 D14 本来就是二阶段构建：D12 DSU 文件系统 + R7 原生 boot → 物理卷适配、Power HAL、AVB → 全量 A/B OTA。`release/build.py` 只接受锁定的四份二进制输入，不用物理 D12 或 D14 成品、不读旧构建目录。**仅克隆 Git 不足以复现**：须另取经授权的私有输入包。平台源码开发见 [platform](platform/BUILD.md)，其普通 `m` 输出不能冒充此版本。

1. Linux x86_64，Python 3.14、protobuf 7.36.2、OpenSSL 3.6、JDK 21、Clang/LLVM 21、e2fsprogs 1.47.4、GNU coreutils。使用新的本地输出目录，留出至少 10 GiB 空间。
2. 将 D12 DSU 的 `system.img`、`vendor.img`、`product.img` 和 Q20 R7 的 `boot.img` 原样放进 `$INPUTS`；再放入 [AOSP avbtool.py 1.4](https://android.googlesource.com/platform/external/avb/+/3328b7b60ae384e1a92f44d7e6f3ac021c2b05be/avbtool.py)。完整性见 [inputs.sha256](release/inputs.sha256)，不接受同名其他版本或原机备份。未经授权不要分发这些镜像。
3. 准备 Android 主机工具 `m fec delta_generator aprotoc zip2zip signapk`（LineageOS 锁定版本），保留 `bin/`、`lib64/`、`framework/signapk.jar`。设置 `ANDROID_HOST_OUT` 为该工具包根、`ANDROID_BUILD_TOP` 为下面的发行工具源码根，两者均用绝对路径。后者只需三个上游检出，不需要 OrangeFox 设备仓：

| 源码根下路径 | 上游和提交 |
|---|---|
| `build/make` | [OrangeFox releasetools、公开测试证书](https://gitlab.com/OrangeFox/build/make/-/tree/2709bd0baf0b2ae2299b5f5654bf5e1b46a26370) |
| `system/update_engine` | [OrangeFox OTA protobuf](https://gitlab.com/OrangeFox/system/update_engine/-/tree/96483a4dc3279defe8d2e07abe093de30ec3b04a) |
| `external/avb` | [LineageOS AVB 测试夹具](https://github.com/LineageOS/android_external_avb/tree/1119a81aa94fc4f6d9fc22ec19cb58808f9a63f2) |

在设备仓根运行：

```sh
export PATH="$ANDROID_HOST_OUT/bin:$PATH"
python3 tools/check_config.py
python3 release/build.py "$INPUTS" out
```

`--images-only` 跳过 OTA。脚本校验输入、重打包 boot v2、更新 ext4 文件并回读 SELinux 标签、检查文件系统和 AVB 链（boot 3、system 2、vendor 4），按 [D14.sha256](release/D14.sha256) 核验七张镜像；生成并验证 `Q20-D14-AB-OTA.zip`、payload 签名和分区摘要，最后对照 [OTA.sha256](release/OTA.sha256)。失败后不要发布残留文件。`check_config.py` 默认用脱敏 GPT/LP/AVB 基线；未提供[平台预编译件](prebuilts/README.md)时提示缺失，不影响发行构建。

## 设备状态和风险

- 原厂 A11 与物理版共用 userdata，实际 `/metadata` 在 `md_udc`。D14 只允许 `/data` 重新初始化，沿用 `/metadata/vold/q20_d12_b`；两种 fstab 文件名分别对应早期 `mt6771` 和运行时 `mt8788`。**不清数据的 OTA 标志不保证旧加密数据可用。**
- 保留前置 270°、MT6771 HCI 规避、双周期 SurfaceFlinger、32/64 位图形等待回退、网络 BPF、音频空区间、WebView 及展开的 APEX。D14 新增 INTERACTION 前台 uclamp 60，0 或过长请求限制为 150 ms，负数不续期。不含 D13 有界背压或 D15 BootControl 客户端。
- 历史实测覆盖桌面、蓝牙开启/搜索、前后摄预览及物理 B 分流、Recovery 安装；不是所有外设在 D14 上的回归认证。HIDL BootControl 1.1 的启动成功确认仍需核实，不能假定系统能自动确认。未认证硬件密钥、蓝牙通话、蜂窝、GNSS、长期功耗、完整 VINTF/neverallow。
- OTA 更新另一槽七分区，不含 DTBO、固件或 Recovery。需匹配启动链、DTBO、A/B HAL 和无在途更新。禁用快照，6 GiB super 可容纳原厂 A + D14 B，但**不能容纳两份 D14**。不可据此启用滚动 OTA；勿回刷历史 para 或直接写入 DSU 镜像。

## 维护与来源

设备配置沿用文件内 LineageOS Apache-2.0 声明；平台补丁遵循各上游原许可。`proprietary-files.txt` 是带 COW 的 vendor 基座文件索引，不证明固件纯净或授予再分发权。原厂内核、DT、MTK HAL、固件及衍生镜像均不在 Git 中；公开发行前核实授权、GPL 对应源码及未标许可文件的权属。

确认 CNB 私有项目和历史审查完成后，维护者可用 `git remote add cnb "$Q20_LINEAGE_CNB_URL"` 配置远程，URL 不带凭据。云端只读挂载版本化输入和工具包，隔离输出，保存提交号、校验清单及 ZIP。生产签名、分区容量和完整回滚演练通过前不启用公开 Release 或 OTA 源。

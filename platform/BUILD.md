# 从源码编译 Q20 的 D14-S

[build_d14s.sh](../release/build_d14s.sh) 会编译 LineageOS 23.2，打包七张分区镜像和 `Q20-D14-S-AB-OTA.zip`。整个过程在电脑上完成，不连接平板，也不用挂载原厂镜像。

要复现 `Q20-D14-AB-OTA.zip`（文件名里没有 `-S`），请看[旧版 D14 的打包记录](../release/D14.md)。那一版用的是另一套输入。

## 准备工作

用 Linux x86_64 的 Android 构建环境，另装 Bash、Git LFS、repo、Python 3.11 或更新版本、Python 的 `protobuf` 包、OpenSSL 和 e2fsprogs。JDK 用源码树自带的。下面的同步命令用 repo 2.73 跑过。

先检出本仓的 `lineage-23.2` 分支，再新建一个空目录放 Android 源码。进入空目录，按实际路径修改下面几个变量。原厂输入要用完整分区文件，先对一下[三个文件的 SHA-256](../prebuilts/README.md)。

```bash
Q20_TREE=/path/to/android_device_huaruian_q20
OEM_BOOT=/path/to/boot_a.img
OEM_DTBO=/path/to/dtbo_a.img
OEM_VENDOR=/path/to/vendor_a.img
NEW_OUTPUT=/path/to/q20-d14s
```

`NEW_OUTPUT` 放在源码树外，**不要提前创建这个目录**。除了编译 Android 本身占用的空间，打包所在的分区还要留至少 12 GiB。请使用干净的源码树，不要复用旧版的 `out/`。

## 用 CNB 编译

维护者可以从本仓根目录直接构建全量 OTA。电脑上要有 Python 3.11+、Git、Git LFS、curl 和已登录的 CNB CLI。把有权上传的三份原厂镜像放在同一目录，按[校验清单](../.cnb/stock.sha256)命名。输出目录不要提前建。

```bash
# GitHub 上的 lineage-23.2 更新后，同步到这个项目的 CNB 私有镜像
bash .cnb/sync-github.sh
# 只检查原厂文件、仓库可见性和版本，不上传、不计构建核时
python3 .cnb/run.py /path/to/inputs /path/to/new-output --check
# 完整构建
python3 .cnb/run.py /path/to/inputs /path/to/new-output
```

先用 8 核同步清单，再找命中 `.repo` 缓存的 48 核节点，从空 `out/` 编译。已经预热过可以加 `--warm`。连续八次没命中就停。推送代码不会自动构建。

脚本要求本地、GitHub 和 CNB 分支头一致。默认只用免费额度，按两段任务的超时上限加余量检查。`--extra-core-hours N` 是允许本月累计超出免费额度的核时上限，可能产生费用。请保持电脑联网直到下载结束。

原厂镜像只作为本次提交的临时私有附件上传，结束后删除，中断时最长保留一天。成品附件保留 14 天。电脑上会收到 `Q20-D14-S-AB-OTA.zip`、`SHA256SUMS` 和 `metrics.txt`。清单还列出云端验证过的七张镜像，本地只校验下载的 ZIP 即可。**有附件时不要把 CNB 镜像改成公开。**

## 同步源码

[lineage.locked.xml](lineage.locked.xml) 固定了 [LineageOS 各项目的版本](https://github.com/LineageOS/android/tree/84e40f4b7f32360505019b1fc468392766e5003c) 和额外的 VNDK 30 快照。最后的 `git clone` 会把本地设备仓的 `lineage-23.2` 分支克隆到 Android 源码树里。未提交的改动不会一起复制。

```bash
# 构建账户还没配置过 Git LFS 时执行一次
git lfs install --skip-repo

repo init --standalone-manifest -u "file://$Q20_TREE/platform/lineage.locked.xml" --git-lfs --depth=1
repo sync -j4 --no-tags
git clone --no-local --branch lineage-23.2 "$Q20_TREE" device/huaruian/q20
```

## 编译全量 OTA

接着在同一个终端、同一层目录运行。默认用 12 个并行任务，内存吃紧可以调小 `JOBS`。

```bash
JOBS=12 bash device/huaruian/q20/release/build_d14s.sh \
    "$OEM_BOOT" "$OEM_DTBO" "$OEM_VENDOR" "$NEW_OUTPUT"
(cd "$NEW_OUTPUT" && sha256sum -c SHA256SUMS)
```

成功后，`$NEW_OUTPUT` 里有 OTA、校验清单和对应的七张镜像。

| 分区 | 大小 | 内容 |
| --- | --- | --- |
| `system`、`product` | 2304、640 MiB | 这次从源码编出的系统和应用 |
| `vendor` | 432 MiB | 原厂 ext4 镜像，末尾补零，沿用原厂 AVB 描述符 |
| `boot` | 32 MiB | 原厂内核、内嵌 MTK DT 表和新编的首阶段 ramdisk，按 boot v2 打包 |
| `vbmeta_system`、`vbmeta_vendor`、`vbmeta` | 各 8 MiB | system 和 product 共用一份校验信息，vendor 单独签名，顶层 vbmeta 串起整条 AVB 链 |

[打包脚本](../release/d14s.py) 会只读检查 ext4、关键文件和 SELinux 标签，用实际内核配置、启动时生效的 vendor 声明和平台 APEX 跑 `checkvintf`。它还会验证 AVB、整包和 payload 签名，从最终的 ZIP 解出七张镜像，逐张比对 SHA-256。全部通过才会生成指定的输出目录。

验包时没有连接设备，无法判断实机能否启动或解密。这个 `userdebug` 包用两套公开测试密钥签名，要求测试机的启动链、DTBO 和 A/B HAL 都匹配。OTA 不要求清数据，也不带 DTBO、固件或 OrangeFox。更新 boot 会覆盖目标槽附加的 Recovery。不要重锁 bootloader。

更新前先确认没有未完成的 OTA 或快照合并。这个包不用快照，两个槽的逻辑分区得同时放进 6 GiB 的 `super`。一套 D14-S 占 3376 MiB，两套要 6752 MiB。原厂 A 加 D14-S B 在容量上放得下，**不能从 D14-S B 再往 A 滚动升级**。`check_config.py` 能核对 GPT、分区组上限和静态大小，看不到实机上的碎片、快照或密钥状态。

### 空白 Data 能启动吗？

能。实测用的是已经解锁的 A/B 版 Q20。**格式化 Data 会清空两个槽共用的内部存储。** 想保留已有的 LineageOS 数据，就别格式化，也别动密钥目录。

这次用 A 槽常规版 OrangeFox 格式化 Data，保留了 `md_udc`。为了确认系统会生成新密钥，测试时特意把旧的 D14-S 密钥目录改了名。刷完全量 OTA 后，给 B 槽的新 boot 装回了 FBE 版 OrangeFox。

常规版格式化后留下的是空白 ext4。B 槽第一次开机时，`vold` 用软件 KeyMint 生成了新密钥，原地加密这个文件系统。重启后用户 0 能解锁，启动成功位和检查点也都确认过了。直接擦空 `userdata` 没有这张 ext4 文件系统，别把两种操作当成一回事。

### 如果卡在 webview.apk 校验

`repo sync` 成功后，磁盘上的 APK 有时仍是个一百多字节的 Git LFS 指针。[apply-patches.sh](apply-patches.sh) 在改源码前就会检查这个文件。先用 `git lfs env` 确认过滤器已经装好，再从源码根目录补拉 APK。

```bash
(cd external/chromium-webview/prebuilt/arm64 && git lfs pull --include webview.apk)
```

修好后直接重跑构建命令。脚本会先检查整组补丁能不能应用，已经打过的会跳过。不要删掉 WebView、设置 `ALLOW_MISSING_DEPENDENCIES` 或关闭 ABI、SELinux 检查来绕过报错。

## 只编译 system 和 product

如果只改了平台代码，想先看能不能编过，可以在同步完源码后单独跑下面几步。只检查编译时可以跳过 `prepare_vendor.py`。要配合原厂 vendor 启动，就得在 `lunch` 前运行它。全量 OTA 脚本已经包含下面这些步骤。

```bash
q20=device/huaruian/q20
python3 "$q20/tools/prepare_prebuilts.py" "$OEM_BOOT" "$OEM_DTBO"
python3 "$q20/tools/prepare_vendor.py" "$OEM_VENDOR"
python3 "$q20/tools/check_config.py" --quiet
"$q20/platform/apply-patches.sh" "$PWD"

export Q20_AVB_KEY=external/avb/test/data/testkey_rsa2048.pem
source build/envsetup.sh
lunch lineage_q20 bp4a userdebug
m nothing
m systemimage productimage
```

`m nothing` 只检查产品配置和构建图。编完后到 `out/target/product/q20/` 看 `system.img` 和 `product.img`，也要核对 `system/system_ext/apex/com.android.vndk.v30.apex` 与 `product/app/webview/webview.apk`。要检查是否依赖旧文件，可以再换一个空的 `OUT_DIR` 重编。

普通 `m` 只在 vendor 目录里放少量配置，所以[补丁 07](patches/07-build-vintf.patch) 只跳过这部分不完整的 vendor 检查。别拿它当整张 vendor 镜像用。全量 OTA 用原厂 vendor 做兼容性检查。

## 原厂 vendor 怎么配合 Android 16 启动

D14-S 把适配用的配置放在 system 里，保留 vendor 原有的文件系统和哈希树。

[prepare_vendor.py](../tools/prepare_vendor.py) 用 `debugfs` 只读提取原厂文件，生成五份配置，放在 Git 忽略的 `prebuilts/oem-vendor/` 下。[device.mk](../device.mk) 把它们装进 `/system/etc/q20-vendor/`。[补丁 19](patches/19-oem-vendor.patch) 在加载 SELinux 策略前，将这五份文件只读绑定到 vendor 的八个路径。任何一处绑定失败，启动就会停止。

| system 里的文件 | 在 vendor 上覆盖什么 | 改动 |
| --- | --- | --- |
| `fstab` | `fstab.mt6771`、`fstab.mt8788` | 复用 `/metadata/vold/q20_d12_b`，去掉 `formattable` |
| `init.rc` | `init.mt6771.rc`、`init.mt8788.rc` | 去掉直接对原始 userdata 运行的 `tune2fs` |
| `manifest.xml` | VINTF 设备声明 | 声明软件 KeyMint 及配套服务 |
| `keymaster.rc` | 原厂 Keymaster 和证明服务的两份启动脚本 | 不启动旧服务 |
| `attestation.xml` | 设备 ID 证明的权限文件 | 撤下对应能力声明 |

两个 SoC 名都要保留。早期启动用 `mt6771`，Android 运行时报告 `mt8788`。密钥目录名里的 `d12` 也别改，已有加密卷的密钥就在这里。编译时用不到 D12 镜像。

补丁 15、16、19、20 要一起用。其中[补丁 20](patches/20-oem-vendor-label.patch) 给挂载源设置 `vendor_configs_file` 标签，system_ext 的 30.0 兼容策略保留两项 TrustKernel RPMB ioctl 权限。前摄方向由 system 设为 270°。原厂 Power HAL 和场景表保持原样，没有旧版 D14 的 `INTERACTION` 提升。MP2 解码遇到的空区间由 [framework 音频补丁](patches/04-audio.patch) 处理，无需改原厂媒体 XML。

**回退原厂 vendor 试验时**，把先前配套的 `system`、`vendor`、`vbmeta_system` 和 `vbmeta_vendor` 一起恢复。不要单独把原厂 vendor 配给旧系统，也不要恢复旧 `para` 或格式化 userdata。首阶段 ramdisk、密钥目录和 AVB 链都得匹配。

## 能找到 Keymaster，为什么还是报 -49？

即使系统能找到 HAL，Gatekeeper 也能打开会话，TrustKernel 仍可能拒绝 Keymaster 发来的命令。可以从 Android 源码根目录运行下面任一条命令，查看设备状态或统计已有日志。

```bash
adb shell sh < device/huaruian/q20/tools/q20_tee_diag.sh
sh device/huaruian/q20/tools/q20_tee_diag.sh --logs < boot.log
```

脚本不发起密钥操作，也不输出原始日志。读不到内核日志、缓冲区已经轮转或日志被筛过时，计数也可能是零。

| 旧测试环境 | TKCore 日志 | 实际结果 |
| --- | --- | --- |
| A 槽 hook6 | `VERIFY_STATE: 1 TRIAL_STATE: 2` | Keymaster TA 收到了 HMAC 和生成密钥的请求 |
| 物理 B 槽 R8 和 A 槽 DSU D2 | `VERIFY_STATE: 2 TRIAL_STATE: 0` | TA 已加载，TKCore 随后拒绝执行，报 `TrustKernel OS running on un-verified devices` |

第二种情况下 HAL 返回 `0xffff000f`，来源为 `3`，Keystore 收到 `SECURE_HW_COMMUNICATION_FAILED`（`-49`）。D2 里 vold 两次生成卷密钥都失败了。两组日志都有 RPMB 和外部证书报错，单凭这些报错判断不了 RPMB 是否损坏、试用是否到期或哪个槽的固件有问题。

遇到同样的拒绝，先找原厂确认设备授权和 TrustKernel 固件是否匹配。现有卷继续用软件 KeyMint。别在共用的卷上直接换后端、重新初始化 RPMB 或覆盖 persist。即使硬件服务恢复了，软件密钥也不会自动迁移。先在独立测试卷上验证生成密钥、重启后使用和锁屏解锁。

## 维护平台补丁

- Q20 的 `/product` 是独立分区，`/system_ext` 在 system 里。默认 GSI 规则会跳过真正的 `/product`，还和设备配置安装到同一位置。补丁 10 只在产品自带规则时关闭默认模块，Q20 的 [skip_mount.cfg](../configs/skip_mount.cfg) 只跳过 `/system_ext`。
- VNDK 30 要同时有 `prebuilts/vndk/v30`、兼容的 Blueprint 和 `packages/modules/vndk/apex` 模块。升级时也要回测蓝牙、两种 ABI 的图形等待、音频、旧 cgroup 路径和[原厂 4.14 内核上的网络](BPF-COMPATIBILITY.md)。旧 cgroup 路径能用不代表资源隔离已经完整。
- 早期平台直接生成的 boot 是不带 DTB 的 v0。这里需要带 MTK DT 表的 v2，首阶段 init、LK 参数和 AVB 链都要单独核对。别复制旧的诊断版 init、vold、libselinux、启动跟踪服务或带主机绝对路径的 VINTF 矩阵。

这些补丁按当前清单维护，分发时仍需遵守各上游许可和 NOTICE 要求。

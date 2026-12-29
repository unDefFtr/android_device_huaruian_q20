# D14-S · LineageOS 23.2 平台构建

D14-S 从锁定源码和三份原厂分区输入构建七张物理镜像和一份全量 A/B OTA。历史 D14 的 `release/build.py` 使用另一套二进制输入。不要混用旧镜像、旧 `out/` 或普通 `m` 生成的 vendor 片段。

## 干净检出

先设置 `OEM_BOOT`、`OEM_DTBO` 和 `OEM_VENDOR`，分别指向有权使用的原厂 `boot_a`、`dtbo_a`、原始 ext4 `vendor_a` 全分区文件，见 [预编译件](../prebuilts/README.md) 和下方原厂 vendor 说明。构建不访问设备，不挂载原厂镜像。

使用 Linux x86_64 Android 构建环境、Bash、Python 3、Git LFS、repo（验证版本 2.73）。`Q20_TREE` 是已检出 `lineage-23.2` 的设备仓绝对路径。下列命令在新的 Android 工作目录执行，固定设备仓提交和 [上游基线](https://github.com/LineageOS/android/tree/84e40f4b7f32360505019b1fc468392766e5003c)；`lineage.locked.xml` 也锁定了额外的 VNDK 30 快照。

```bash
# 如尚未安装 Git LFS 过滤器，在构建账户下执行一次：
git lfs install --skip-repo
repo init --standalone-manifest -u "file://$Q20_TREE/platform/lineage.locked.xml" --git-lfs --depth=1
repo sync -j4 --no-tags
git clone --no-local --branch lineage-23.2 "$Q20_TREE" device/huaruian/q20
q20=device/huaruian/q20
```

`repo sync` 成功不代表 LFS 已展开。补丁入口先验证 ARM64 WebView，再对整组补丁预检，已应用的跳过。若 APK 仍是指针，先确认 `git lfs env` 已配置过滤器，在 `external/chromium-webview/prebuilt/arm64` 执行 `git lfs pull --include webview.apk`，然后重新运行补丁入口。不要删掉 WebView 来绕过构建失败。

## 全量 A/B OTA

另需 Python 3.11+ 和 protobuf、OpenSSL、e2fsprogs。使用源码自带的 JDK 和两套 AOSP 公开测试密钥，仅用于 `userdebug`。`NEW_OUTPUT` 设为源码树外尚不存在的目录，除平台编译空间外预留至少 12 GiB 用于打包。下列命令在上述源码根运行。

```bash
JOBS=12 bash "$q20/release/build_d14s.sh" "$OEM_BOOT" "$OEM_DTBO" "$OEM_VENDOR" "$NEW_OUTPUT"
(cd "$NEW_OUTPUT" && sha256sum -c SHA256SUMS)
```

脚本校验 OEM 输入、生成适配配置、应用平台补丁，编译 system、product、内核副本、首阶段 ramdisk 和所需主机程序。打包阶段生成 MTK boot v2，沿用原厂 vendor 的 AVB 描述符并在镜像末尾补零至 432 MiB。只读检查 ext4、关键文件和配置标签，以原厂内核配置、运行时 vendor 声明及平台 APEX 检查 VINTF。验证 AVB 链、整包和 payload 签名，从最终 ZIP 还原并核对全部分区后才发布目录。失败后可在同一独立源码树修正问题并重跑，已有输出目录不会被覆盖。

`Q20-D14-S-AB-OTA.zip` 含 `system`、`product`、`vendor`、`boot`、`vbmeta_system`、`vbmeta_vendor` 和 `vbmeta`，另附对应镜像与 SHA-256 校验清单。包不要求清数据，不含 DTBO、固件或 OrangeFox。更新 boot 会替换目标槽中附加的 Recovery。无快照，需要当前槽和目标布局同时装入 6 GiB super。原厂 A 加 D14-S B 符合静态预算，两份 D14-S 超限。不可直接从已运行 D14-S 的 B 槽向 A 滚动升级。离线验包不能确认实机空间、引导或解密，不要重锁。

## 单独构建平台目标

只做平台开发时，从干净检出运行以下预处理，再执行 `lunch`。

```bash
python3 "$q20/tools/prepare_prebuilts.py" "$OEM_BOOT" "$OEM_DTBO"
python3 "$q20/tools/check_config.py" --quiet
"$q20/platform/apply-patches.sh" "$PWD"
```

```bash
export Q20_AVB_KEY=external/avb/test/data/testkey_rsa2048.pem
source build/envsetup.sh
lunch lineage_q20 bp4a userdebug
m nothing
m systemimage productimage
```

`m nothing` 只验证产品配置和构建图。镜像验收还需核对 `out/target/product/q20/` 下 `system/system_ext/apex/com.android.vndk.v30.apex`、`product/app/webview/webview.apk` 和两张实际镜像，再用另一个空 `OUT_DIR` 复建。调试用 `userdebug` 和公开测试密钥不得用于生产。不要传 `ALLOW_MISSING_DEPENDENCIES` 或关闭 ABI/SELinux 检查。

## 原厂 vendor 试验（userdebug）

只适用于 UFS/Himax 的 Android 11 `vendor_a.img`，SHA-256 为 `9001ba5eb677284a1240d977b5b07d9b6b8becbc167ee94c48cc90c24da0a1b8`。在独立源码树中应用补丁后、`lunch` 前运行以下命令。需要 Python 3.11 以上和 `debugfs`。

```bash
python3 device/huaruian/q20/tools/prepare_vendor.py "$OEM_VENDOR"
```

脚本只读原厂镜像，在设备仓被忽略的 `prebuilts/oem-vendor/` 下生成五份配置。`device.mk` 把配置装入 `/system/etc/q20-vendor/`。原厂和适配版的 `media_codecs_mediatek_audio.xml` 相同，MP2 仍由 `04-audio.patch` 在 framework 处理。`Unsupported mediaType audio/mpeg-L2` 可单独出现，应检查其后是否发生 UBSan 下溢、进程退出和开机循环。

- `19` 在 SELinux 策略加载前把签名 system 中的文件只读绑定到原厂 vendor 的八个配置路径。两份 fstab 保留 `/metadata/vold/q20_d12_b` 并去掉 `formattable`，两份 MTK init 脚本去掉裸 userdata 的 `tune2fs`。任一绑定失败时终止启动。该方案仅供已初始化的加密卷使用。
- `15`、`16`、`19` 和 `20` 配合使用。沿用软件 KeyMint，运行时替换 HAL 声明、屏蔽旧 Keymaster 和证明服务启动项、撤下设备 ID 证明能力声明。`20` 为挂载源保留 `vendor_configs_file` 标签。system_ext 的 30.0 兼容策略承接原有两项 TrustKernel RPMB ioctl 权限。前摄方向由 system 设置，原厂 Power HAL 和场景表保持原样，不含 D14 的 INTERACTION 提升。
- 必须配套已验证的 Q20 首阶段 ramdisk、现有密钥目录、上述 system 和匹配的 AVB 链。不要将原厂 vendor 单独配给旧系统。B 槽试验采用原厂 vendor 哈希树描述符，单独签名 `vbmeta_vendor`，在 432 MiB 逻辑分区的原厂镜像后补零，不改 super 布局。回退时成对恢复之前的 system、vendor、vbmeta_system、vbmeta_vendor。不要恢复旧的 para 或格式化 userdata。

## TrustKernel Keymaster 4.0 诊断

用 `adb shell sh < device/huaruian/q20/tools/q20_tee_diag.sh` 查询当前槽、密钥服务和日志计数。已有日志可用 `sh device/huaruian/q20/tools/q20_tee_diag.sh --logs < boot.log` 离线汇总。内核日志受限、缓冲区轮转或日志筛选都可能导致计数为零。脚本不发起密钥操作，不输出原始日志。

历史 A 槽 hook6 的 TKCore 报 `VERIFY_STATE: 1 TRIAL_STATE: 2`，能看到 Keymaster TA 处理 HMAC 和生成密钥的请求。物理 B 槽 R8 和 A 槽 DSU D2 报 `VERIFY_STATE: 2 TRIAL_STATE: 0`，TA 加载后 TKCore 拒绝执行，记录 `TrustKernel OS running on un-verified devices`。HAL 返回 `0xffff000f`、来源 `3`，Keystore 收到 `SECURE_HW_COMMUNICATION_FAILED`（`-49`）。D2 中 vold 两次生成卷密钥均失败。两种状态都有 RPMB 和外部证书错误，不能据此认定 RPMB 损坏、试用到期或某个槽的固件有误。Gatekeeper 打开会话也不能证明 Keymaster 可用。

若复现上述 TEE 拒绝，需由原厂确认设备授权及匹配的 TrustKernel 固件。保留现有软件 KeyMint，勿在共享卷上直接更换后端、重新初始化 RPMB 或覆盖 persist。恢复硬件服务后应先在独立测试卷验证生成、重启后使用与正常锁屏解锁，再评估迁移。现有软件密钥不会自动变成硬件密钥。

## 与 D14 的边界

- 默认 GSI `skip_mount.cfg` 会跳过真实 `/product`，且与设备安装路径冲突。仅在产品提供自有规则时关闭该 GSI 模块，Q20 仅跳过 `/system_ext`。
- 物理 D12 到 D14 的 vendor 文件差异仅有 `powerscntbl.xml` 和 Power HAL；从原厂重建时还须保留前摄属性、两个 fstab、两份 init 对 userdata 的保护、KeyMint 声明和策略变更。保留 `q20_d12_b` 目录名是为了兼容已有加密卷，不是依赖 D12 镜像。
- 不复制旧诊断 init、vold、libselinux、引导跟踪服务或含主机路径的 VINTF 矩阵。历史平台 boot 是无 DTB 的 v0，D14 是带 MTK DT 表的 v2；后续须独立验证首阶段 init、LK 参数和 AVB 链。

- 保留 4.14 网络、蓝牙、双 ABI 图形等待、音频空区间、旧内核 cgroup、TrustKernel 等待和加密格式化失败保护。VNDK 30 同时需要 `prebuilts/vndk/v30`、兼容的 Blueprint 和 `packages/modules/vndk/apex` 模块。补丁仅用于本清单，不改变各上游许可或 NOTICE 分发义务。
- 逻辑镜像容量采用 D14 的 2304 / 640 / 432 MiB（system / product / vendor），不是原厂 A 槽的尺寸。校验器对物理 GPT、组上限及原厂基座加目标槽的静态容量进行检查，未考虑实时快照和碎片，不能用于判断当前设备可否安装。
- `userdebug` 已包含软件 KeyMint 和配套服务策略，仅供开发。原厂内核试验、旧四字节修改的限制及网络验证见 [BPF 兼容性](BPF-COMPATIBILITY.md)。独立 DTBO 不可替代嵌入的 DT 表。单独平台目标不生成物理发行包。平台内的 vendor 检查例外限于不完整的厂商片段，全量 OTA 的兼容性检查使用实际 OEM vendor。cgroup 兼容也不代表完整资源隔离。

# 平台开发 · LineageOS 23.2

基线 [LineageOS/android](https://github.com/LineageOS/android/tree/84e40f4b7f32360505019b1fc468392766e5003c) 和 Android 16。`lineage.locked.xml` 固定项目提交，另含 Android 12 发布的 VNDK 30 快照。用支持 standalone manifest 的新版 repo、Git LFS 和 Linux Android 构建环境。不要把设备仓根当作 Android 源码根。

在空目录执行，`Q20_TREE` 为已检出的设备仓绝对路径，`INPUTS` 为私有 D14 输入包，`DTBO` 为对应独立 DTBO 分区文件：

```bash
repo init --standalone-manifest -u "file://$Q20_TREE/platform/lineage.locked.xml" --git-lfs
repo sync -j4
git clone --no-local "$Q20_TREE" device/huaruian/q20
device/huaruian/q20/platform/apply-patches.sh "$PWD"
# 按设备仓 prebuilts/README.md 在新设备树中提取并校验 Image.gz 和 dtbo.img。
echo '94f90645e2067a893e7fa8e4ba9af9db952d87d93a4aac379c58ede83d62f1bd  external/chromium-webview/prebuilt/arm64/webview.apk' | sha256sum -c -
export Q20_AVB_KEY=external/avb/test/data/testkey_rsa2048.pem
source build/envsetup.sh
lunch lineage_q20 bp4a userdebug
m fec delta_generator aprotoc zip2zip signapk
m systemimage productimage
```

补丁只用于干净检出：Connectivity 4.14、MT6771 Bluetooth、双 ABI libgui、音频空区间、旧内核 cgroup、TrustKernel 等待与加密格式化失败保护、构建期 vendor 片段检查及 VNDK Blueprint。缺失 cgroup 控制器时启动可继续，不能假定完整资源隔离。上游源码、补丁和预编译库沿用各项目许可证，VNDK 的构建描述兼容修改不免除原 NOTICE 义务。

`m` 是平台开发入口，并非历史发行配方。未从零验证平台全量编译；普通 Android 产物没有自动合成的 MTK boot v2、完整 vendor、历史软件 KeyMint 服务及展开重签的 APEX 等二次组装内容，不可直接刷入。复现 D14 必须按设备仓 README 使用锁定输入。不要将未验证的新平台镜像替换进该基线。

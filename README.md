# LineageOS 23.2 for HuaRuiAn Q20

这是 HuaRuiAn Q20（PF135 / YCXQ Q20）的非官方 Android 16 设备树，编译时的产品名是 `lineage_q20`。

Q20 有不同的硬件版本。这里用的机器是 MT8788、128 GB UFS、Himax 触控，屏幕分辨率 1200 × 1920，板号 `tb8788p1_64_bsp`。适配基于下面这版 Android 11 固件，沿用原厂 4.14.186 内核（非 GKI）和 vendor（FCM 5、VNDK 30）。

```text
Q20_R_UFS_128_WIFI_Himax_V2000_V1.0_user_20250115_1427
```

**手里还是原厂系统的话，别直接刷这个 OTA。** 我们在已解锁、装好 OrangeFox 的 A/B 测试机上试过从空白 Data 启动，还没在出厂状态的 Q20 上从解锁开始走完整个流程。调试版用公开测试密钥签名，请勿重锁 bootloader，也别存放真实凭据。

## 编译

当前分支 `lineage-23.2` 编出来的是 D14-S。准备好原厂的 `boot_a`、`dtbo_a` 和 `vendor_a`，按[构建说明](platform/BUILD.md)同步源码、编译并打包全量 A/B OTA。

也可以[用 CNB 编译](platform/BUILD.md#用-cnb-编译)。GitHub 是源码主仓，CNB 私有镜像只在手动发起任务时编译。

如果你在找旧版 D14，设备树和打包脚本还在 `d14` 标签。那一版用 D12 DSU 的文件系统和 R7 的 boot 打包，需要当时的四份镜像。具体步骤见 [D14 复现记录](release/D14.md)。

[OrangeFox](https://github.com/undefftr/android_recovery_huaruian_q20) 单独维护。A/B 版的 Recovery 装在 boot 里，更新 ROM 会把目标槽里的 OrangeFox 一起覆盖掉。

## 为什么不能来回切槽升级？

D14-S 直接更新另一槽的七个分区，不走 DSU，也不带 DTBO、固件或 Recovery。要留意两个槽共用的 `super` 和 `userdata`。

`super` 一共 6 GiB，按分区大小算，原厂 A 加 D14-S B 放得下，两份 D14-S 就放不下了。这个包不用快照，所以已经在 B 槽跑 D14-S 时，**不能再往 A 槽滚动升级**。

原厂系统和 LineageOS 用的是同一个 `userdata`，`/metadata` 实际在 `md_udc`。LineageOS 会去 `/metadata/vold/q20_d12_b` 找密钥。OTA 不要求清数据，但新系统未必能解开旧卷。切槽也恢复不了被清掉的数据。

保留能启动的回退槽和原始备份。不要回写旧 `para`，也不要把 DSU 镜像直接写进物理分区。

## 实机进展

从 A 槽 OrangeFox 刷入源码编译的全量 OTA，B 槽七个分区读回校验通过。保留已有的 LineageOS 数据能进桌面。[从空白 Data 启动](platform/BUILD.md#空白-data-能启动吗)时，约两分钟进设置向导，设好后再开机约 26 秒。

测过 Wi-Fi 重连、休眠唤醒、按应用限制联网和流量统计。蓝牙测到开启和搜索，前后摄测到预览。测试网络没有 IPv6 默认路由，IPv6 HTTPS 没跑通。蓝牙通话、蜂窝网络、GNSS、长期功耗和硬件密钥还没验证。

这些项目是在移植的不同阶段测的。[网络调试记录](platform/BPF-COMPATIBILITY.md)里有各版内核和 vendor 的对比，也解释了后来为什么能换回原厂内核。

## 源码和固件

设备配置的授权见各文件中的 LineageOS Apache-2.0 声明，平台补丁沿用各上游许可。[proprietary-files.txt](proprietary-files.txt) 列出的是带 COW 层的 vendor 文件，不能用来核验原厂镜像，也不授予再分发权。

仓库不带原厂内核、设备树二进制、MTK HAL、固件或打包好的镜像。公开分发前需核实 GPL 对应源码和各文件的再分发许可。在生产签名、分区容量和完整回滚流程验证通过前，不提供公开发行包或 OTA 更新源。

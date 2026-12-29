# Q20 Linux 4.14.186 网络兼容性

适用机型为 MT8788 UFS/Himax Q20，Android 11 vendor 接口、FCM 5、VNDK 30。平台为 `lineage-23.2`、Android 16 QPR2、`BP4A.251205.006`，基线由 [lineage.locked.xml](lineage.locked.xml) 固定。

**状态**　B 槽已分别通过原厂内核配适配版 vendor、原厂内核配原厂 vendor 镜像两轮启动测试，每轮连续监测 907 秒。后一轮依靠签名 system 提供八个只读配置挂载，详见下文。默认采用原厂内核 gzip 流。两轮均使用带 OrangeFox 的 boot v2，保留 A 槽和旧 B 槽镜像，未完成三次断电冷启动。

## 上游选择

审计 [techyminati/fuck-bpf 的 lineage-23.2](https://github.com/techyminati/fuck-bpf/tree/990553ae10efee32d5915c7f098b81a87e76771f) `990553ae10efee32d5915c7f098b81a87e76771f`，以及 `sixteen-qpr2` 的 `03738dbc3cfd7b0b163e4a1e9a7c0ece39fde999`、`seventeen-qpr2` 的 `91ac681019e31bb0ef067b1d8d13f2dd814546c5`，三个分支合计 25 个可达提交。选择与平台分支对应的实现。上游脚本默认执行 `git am --abort`、`git reset --hard` 和 `git clean -fd`，传 `--mb` 时批量 `git am -3`。未运行该脚本。

[camellia 同版移植](https://xdaforums.com/t/rom-16-unofficial-camellia-camellian-lineageos-23-2-09-08-2026.4797310/) 使用 4.14.357 加 5.10 BPF 子系统，不能作为原厂 MTK 4.14.186 支持相同功能的证据。上游 README 中的 4.14 启动记录也未覆盖本机的 ARRAY 写入问题。

| 上游范围 | 取舍和依赖 |
|---|---|
| Connectivity 0001–0008、0011 | 针对无 BPF、空 map、宽松初始化、旧统计或版本分流。Q20 保留真实失败和标准 BPF 统计，撤销早期空 map、旁路 LPM 索引和 xt_qtaguid 尝试。 |
| Connectivity 0009、0010 | `01` 按实际 bpffs 标签验证 CLAT，仅对 4.14.186 放宽 V / 25Q2 最低内核版本。保留加载、attach 和权限错误。0012 的 VPN 热点开关独立于本问题。 |
| system/bpf、system/netd、DnsResolver | 不采用全局允许加载、cgroup attach 或 DNS helper 失败的处理。沿用平台 loader、libbpf_android、netd 和 NetworkStack 的检测及现有内核分支。 |
| system/core | 设备已有 `05` 的旧 cgroup 路径和 `06` 的 TrustKernel、加密失败保护。保留，未新增全局 seccomp 或 SELinux 开关。 |
| kernel/configs、hardware/interfaces | 只选 0007 的 Android R 4.14 文件，`11` 提供 `kernel_config_r_4.14`，`12` 引用它。FCM 5 输出最低 4.14.180。没有修改内核 .config、放宽 S 要求或引入 4.4、4.9、4.19 矩阵。 |
| frameworks/native、system/apex | `03` 在 `epoll_pwait2` 返回 ENOSYS 时用 `epoll_wait`，保留超时。`13` 在 4.14 用缓冲 loop I/O。 |

采用的上游补丁头保留源提交和作者。设备仓 `45ed919` 保存可回放的修改，平台本地提交包括 Connectivity `a5816a0`、kernel/configs `42ce765`、hardware/interfaces `3ab2e8f` / `b0bdbc0` / `eb3dd71`、frameworks/native `41829e9`、system/apex `d62f97b`、system/sepolicy `24ec7c4` / `551634f`、system/extras `baa2d72`。以设备仓补丁为干净检出的入口，不依赖临时诊断提交。

最终修复还需 Connectivity `ac577e7` 和设备仓 `7545b16`。后者把 netd 的独立写入自检纳入 `01`。

## 失败路径与实际边界

- `netbpfload` 在 Tethering APEX 中创建并 pin map，旧 ELF 加载器和 libbpf 路径使用相同的类型选择。`BpfHandler` 在 netd 侧挂接程序。`BpfMap` / `BpfMapRO` 和 JNI 按 pin 路径打开，`BpfNetMaps`、NetworkStack、TrafficController 和 NetworkStatsService 消费同一组 map。失败仍由原调用链报告。没有伪造成功、空统计或静默关闭 UID 防火墙。
- `nativeBpfFdGet` 的 EACCES 与 `network_stack` 读取 `map_netd_configuration_map` 的 AVC 对应。此内核 bpffs 使用统一 `fs_bpf` 标签。`14` 为该域增加目录搜索和文件 getattr/read/write，调整对应 neverallow 例外。由于标签粒度较粗，权限覆盖该标签下通过 DAC 的文件，仍受 map 权限约束。CLAT 保留属主、模式和对象验证。未证明 NAT64/CLAT 端到端可用。
- 对 A 槽 Recovery 临时匿名 map 直接调用 `bpf()`，LPM 插入成功、`GET_NEXT_KEY` 返回 `-524`、`DELETE_ELEM` 返回 `-38`，随后仍可查到该键。HASH 插入、枚举、删除均成功，删除后查询 `-2`。此处 ENOSYS 来自该类型的删除操作。不能从 Java 异常推断缺少整个 syscall 或所有进程的 seccomp 行为。
- 4.14.186 的 `map_netd_local_net_access_map` 改用 HASH 做精确增删和清理。4.14 对应的旧 cgroupskb 程序不查询该前缀表，**没有新版局域网最长前缀过滤和 bind 限制**。不把 HASH 视作 LPM 的通用替代。保留已有 cgroup ingress/egress、UID owner、流量统计和符合版本条件的网络程序。其它多键 ARRAY（如 DSCP 策略）没有通用修复，其非零下标更新不保证可用。
- MTK `ALPS05247589` 在 `array_map_update_elem()` 增加非零下标拒绝。原厂解压偏移 `0x15f344` 是 `28 01 00 35`（`cbnz w8`），历史修改为 `1f 20 03 d5`（`nop`）。这会影响 loader 两元素 ARRAY 自检和运行期更新。A 槽实测带 NOP 的内核将 0、1 分别写成 4640、1，两个写入都返回 0，读回却是 1、0。HASH 对照读回 4640、1。Java 缓存无法证明内核键值正确。
- `01` 仅为 4.14.186 的 `map_netd_configuration_map` 创建两键 HASH，pin 前验证尺寸并初始化两个零值，分离 UID 规则掩码和 A/B 统计选择。loader 自检只容许此版本写 ARRAY 键 1 返回 EINVAL，记录警告。原厂 B 槽 Recovery 实测 ARRAY 键 0 写入成功、键 1 返回 `-22`，读回 4640、0。HASH 读回 4640、1。原厂 LPM 枚举和删除也分别为 `-524` 和 `-38`。
- 首次 Preloader 重复枚举时未跳过 dm-verity 提示，不能把那段记录直接归因于内核。进入 bootanimation 后，ADB 显示 `netd` 约每五秒因 `libnetd_updatable_init` 报 `map write failed (rv=-1)` 和 EINVAL 而 SIGABRT，两个 zygote 重启，`system_server` 不在运行。`BpfHandler::init()` 在强制挂接及 map 初始化之后还创建独立 ARRAY 并写键 1。该权限自检在 4.14.186 上改用与配置表相同的 HASH，保留原来的创建、写入和错误传播。只重刷 `system_b` 和 `vbmeta_system_b` 即完成启动。**本机已验证的启动与网络功能无需四字节修改。**
- 独立的开机问题包括软件 KeyMint 伴随服务注册被拒，以及 `vold` 拒绝原厂 BootControl HIDL 1.1，使启动成功位未写入。`15` + `16`、`device.mk` 和设备策略 `98a76e0` 为调试产品提供软件 KeyMint、SecureClock、SharedSecret 和 RKP。软件实现不提供硬件密钥安全保证。`17` + `18` 接受 1.1 并保留 1.2 专有查询限制，不提前标记成功。旧 `pstore` 曾记录 `vold` 挂载时 `ext4_es_cache_extent` BUG，多个回收样本哈希相同，不能据此给本次重启定因。

## 构建与验收

按 [BUILD.md](BUILD.md) 和 [预编译件说明](../prebuilts/README.md) 在独立检出中准备私有输入。默认提取和校验原厂内核，仅复现历史版本时给两个工具同时传 `--d14-kernel`。执行 `platform/apply-patches.sh` 后按 `lineage_q20 bp4a userdebug` 构建。以下是本次用到的增量目标，需已有匹配的产品输出。

```bash
s=out/target/product/q20/system
m "$s/apex/com.android.tethering.capex" "$s/lib64/libboot_control_client.so" \
  "$s/bin/vold" "$s/bin/apexd" "$s/lib64/libgui.so" "$s/lib/libgui.so" \
  "$s/etc/vintf/compatibility_matrix.5.xml" "$s/etc/selinux/plat_file_contexts" \
  "$s/etc/selinux/plat_sepolicy.cil" system_ext_sepolicy.cil \
  system_ext_sepolicy_and_mapping.sha256 q20-software-keymint bootctl
```

20 个补丁已按锁定 SHA 在临时 index 顺序应用，并在当前树反向检查。两种内核的源码 boot v2 均通过打包、签名、DT 表和 ramdisk 校验，交叉指定错误模式会拒绝。实机包使用已验证的 Q20 v2 启动基座，保留原 ramdisk、内嵌 DT 表和 OrangeFox 载荷，替换为 OEM 原始 gzip 流并重新签名。下表记录前两次使用适配版 vendor 的试验。

本轮为增量测试镜像，沿用非诊断 system 基座、原有 product 和 vendor。更新上述运行库、KeyMint、策略及摘要、FCM 5、CAPEX 和配对的 service-connectivity odex/vdex，保留属主、模式和 SELinux 标签。`bootctl` 单独编译。解包 `original_apex` 和 `apex_payload.img` 后逐字节比对 loader、libnetd_updatable、libnetworkstats、libservice-connectivity 和两个 Connectivity JAR。`e2fsck -fn`、AVB 链及刷后七分区 SHA-256 均通过。合并旧 vendor 的严格 neverallow 冲突清单与基线相同，仍有历史冲突。`userdebug` 原有 `su`、`backuptool` 域例外保留。

| 实机项目 | 旧四字节内核诊断版 | 原厂内核新镜像 |
|---|---|---|
| 开机和稳定性 | B 槽一次 PowerKey 开机，uptime 56–963 秒 `system_server` PID 1207、netd 840、NetworkStack 1649 保持不变，bootanim stopped，Enforcing | 正常重启约 37 秒完成。uptime 54–961 秒共 89 次采样，三个 PID 分别保持 1209、840、1643，bootanim stopped，Enforcing，四项 KeyMint 服务注册成功。未做三次断电冷启动 |
| 网络和休眠 | NetworkStatsService 已初始化。Wi-Fi 连接、断开、重连、DHCP、DNS、IPv4 HTTPS 200、休眠唤醒通过。IPv6 HTTPS 失败 | netstats、connectivity 已注册。Wi-Fi 关闭及手动重连、DHCP、DNS、IPv4 HTTPS 200 和休眠唤醒通过。约 −80 dBm 时系统跳过自动连接。无 IPv6 默认路由，IPv6 HTTPS 失败 |
| 统计、权限和规则 | 应用 HTTPS 200，拒绝时超时且对照进程 200，恢复后 200。实时 UID 计数增长，历史 RX/TX 为 0，轮换后仍写 A 表 | 无 INTERNET 权限应用被拒。固定探针后台权限后，UID 10140 先得 200，启用 OEM_DENY_3 后统计 A、B 两轮均无法解析域名，对照均 200，解除后恢复 200。历史 RX 6225 → 12451 字节，TX 1611 → 3294 字节。规则恢复、测试包卸载 |
| 热点和 VPN | ap0 达到 TetheredState，无上游和客户端验证。VPN 未获用户授权 | WPA2 热点启停通过，ap0 TetheredState、lastError 0，关闭后恢复 Wi-Fi。无上游或客户端转发验证。VPN 无授权，未建隧道 |
| 错误和 AVC | 未见持续的 bpffs AVC，仍有 sysfs 等无关拒绝。接口切换产生 12 条 local network 清理错误 | 未见接口清理错误、网络 BPF 崩溃或持续 bpffs AVC。开机期 CPU UID BPF 三项跟踪失败、lmkd memevents ringbuf 缺失。仍有 sysfs AVC，关闭热点时出现 dnsmasq broken pipe 及 ap0 已移除日志 |

`vold` 记录 `Marked slot as booted successfully` 和 `Checkpoint has been committed`。普通 shell 运行临时 bootctl 无法取得 HAL，因此未从 shell 独立读取成功位。最终运行中的 `libnetd_updatable.so` 与新 APEX 一致，SHA-256 为 `0d325831d2e0b5e76e12b659cdd7b87e8b5edd0b2f98e2ad976f3153ea73007a`。

原厂内核搭配适配版 vendor 的镜像 SHA-256 如下。未提交镜像或密钥。

```text
a1fa011eb9dede6e5292d72a70929a131ded14760851d360b6ab75e7868cedc6  boot.img
47b5da11b9b22240f0f83105be1d1e14bc23ec0feb88548fa336870514694749  system.img
305605cac5d265d84fe53e7000c5f731b6d0590192e528941f92e7e385b8ab01  vbmeta_system.img
dcd5ba87200b0f8ce4985b4d25e4b0f3bc3f521225dd3e7fb4da3adaded571cf  com.android.tethering.capex
```

## 原厂内核与原厂 vendor 镜像组合

设备仓 `4788b19f2e`、system/core `320badd678` 和 system/sepolicy `d07fcad460` 对应 [原厂 vendor 试验配方](BUILD.md#原厂-vendor-试验userdebug)。`checkvintf` 以 4.14.186 和实机内核配置返回 `COMPATIBLE`。合并后的 SELinux 策略与上一轮逐字节一致。OrangeFox 只写 B 槽以下四项，七分区回读通过。`vendor_b` 前 416886784 字节与 OEM 镜像 SHA-256 `9001ba5eb677284a1240d977b5b07d9b6b8becbc167ee94c48cc90c24da0a1b8` 一致，剩余空间补零。

```text
4704a2c525d836b1f5cb2965cedffd9d9796fbfee1fab69d9ff65648432b544a  system.img
d55a67f7bcca08f48e3aefd68f61f6406ef616b17334583d75db870dfea80b41  vendor.img
411da2d0add8c667f82e61cb1d2a5ffe69b3f70c0a448a5acb51134e2fc49971  vbmeta_system.img
133bb21a52e0067f79efc9e2dea8b3a7d234eac6ea12a961c02218903a89bf50  vbmeta_vendor.img
```

- B 槽 uptime 27.63 秒已开机。`vold` 复用 `/metadata/vold/q20_d12_b/key`，用户 0 为 `RUNNING_UNLOCKED`，共享存储可访问。启动成功已确认，本轮没有活动检查点。八个配置挂载均为只读且与 system 源文件一致。原厂媒体 XML、Power HAL、场景表、vendor 策略四项摘要与 OEM 一致。软件 KeyMint 四接口均注册，前摄方向 270°，休眠唤醒后 IPv4 HTTPS 200。
- uptime 45 至 952 秒共 89 次采样。`system_server`、netd、NetworkStack PID 保持 1197、833、1726，bootanim stopped，Enforcing。未见网络 BPF、RPMB 或 vendor 配置相关 AVC，仍有 sysfs AVC、CPU UID BPF 跟踪失败及 lmkd ringbuf 缺失。无 INTERNET 权限应用被拒，OEM_DENY_3 在 A、B 表轮换时均拦截探针，两轮对照均 200。解除后探针恢复 200，历史 RX 6226 → 12451、TX 1611 → 3222 字节。无 IPv6 默认路由，IPv6 HTTPS 未通过。
- 原厂 `OMX.MTK.AUDIO.DECODER.MP2` 仍触发 `Unsupported mediaType audio/mpeg-L2` 警告，未触发 UBSan。32 和 64 位进程解码 480 ms、48 kHz 双声道、192 kbps 的 1 kHz MP2 测试音，均得到相同的 23040 帧 PCM。原始探针把末尾 529 帧补零计入过零频率，两个探针进程断言失败。与 FFmpeg 参考对齐后有效部分为 1 kHz，两声道相关系数均超过 0.9999999。两种 ABI 的应用通过静音 `MediaPlayer` 自动选中原厂组件，`AudioTrack` 各接收 23040 帧。有一次 ALSA 时间戳读取失败，未验证扬声器听感。
- **选码限制**　原厂 OMX 节点未声明声道范围。按 MIME 选码和 `createDecoderByType` 成功，传入 48 kHz、双声道的 `findDecoderForFormat` 返回 `null`。依赖完整格式预筛选的应用可能跳过该解码器。未向原厂 XML 添加未经验证的能力范围。

## 维护

安全更新或 QPR 升级时先固定新 manifest，在干净树回放补丁。核对 pin 路径、键值宽度、map 类型、初始化时序、旧程序是否新增 LPM 查询、Mainline 实际挂载版本、FCM 和 BootControl HAL。若旧程序开始查询前缀，需重新评估 HASH 替代。每次用真实 UID 在两次 `dumpsys netstats --poll` 前后验证联网拒绝和恢复，核对历史统计、接口切换清理、启动成功位和 15 分钟稳定性。保留可回退槽，禁止用旧镜像的验证结论替代新版本实测。

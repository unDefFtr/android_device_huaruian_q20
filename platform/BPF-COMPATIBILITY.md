# Q20 原厂 4.14.186 内核上的 netd 启动问题

换回原厂内核后，平板一直停在开机动画。连上 ADB 能看到 `netd` 大约每五秒就崩一次，两个 zygote 也跟着重启，`system_server` 根本没跑起来。每次崩溃前，`libnetd_updatable_init` 都报同一个错。

```text
map write failed (rv=-1)
```

报错时 `errno` 是 `EINVAL`。最后查到 `netd` 在启动自检时，往一张只有两个元素的 BPF ARRAY 里写键 1。偏偏这台机器的原厂内核只让写键 0。

**现在用原厂内核就能启动，旧版 D14 改内核的那四个字节可以省掉了。** 修复在 [01-connectivity.patch](patches/01-connectivity.patch)。在 Q20 上，netd 的配置表和写入自检都改用 HASH。B 槽先用适配版 vendor，后来又换回原厂 vendor。两轮都测了 Wi-Fi、按 UID 拦截联网和历史流量统计。

以下记录来自 MT8788、UFS、Himax 版 Q20。系统是 [lineage-23.2](lineage.locked.xml)（Android 16 QPR2，`BP4A.251205.006`），搭配 Android 11 vendor 接口、FCM 5 和 VNDK 30。实机用的是带 OrangeFox 的 boot v2 和当时的增量测试镜像。

## 写入成功，为什么流量统计还是零？

旧内核改过一处跳转，绕开了 MTK `ALPS05247589` 在 `array_map_update_elem()` 里加的非零下标检查。改完以后确实能开机，应用联网时的实时计数也会涨。可是切到 B 表以后，数据还在往 A 表里写，历史收发字节数始终为零。

在 Recovery 里建一张临时 map，先给键 0 写 `4640`，再给键 1 写 `1`，然后直接用 `bpf()` 把两个值读回来，问题就很明显了。

| 测试 | 写键 0 | 写键 1 | 读回键 0 | 读回键 1 |
| --- | --- | --- | --- | --- |
| B 槽原厂内核，ARRAY | 成功 | `-22`（EINVAL） | 4640 | 0 |
| A 槽旧修改版内核，ARRAY | 成功 | 成功 | **1** | **0** |
| 两边的 HASH 对照 | 成功 | 成功 | 4640 | 1 |

旧版把解压后内核偏移 `0x15f344` 处的 `28 01 00 35`（`cbnz w8`）改成了 `1f 20 03 d5`（`nop`）。去掉检查后，第二次写入把键 0 覆盖了。光看返回值或 Java 层的缓存都看不出这个问题。

这两个键在 `map_netd_configuration_map` 里分别存 UID 防火墙规则掩码和当前使用的统计表编号。写串了，切换统计表就会改掉防火墙规则。所以回归测试还得在 A、B 两张统计表上各做一次联网拦截。

## 为什么改了配置表还卡开机动画？

启动时有三处会写 map，很容易漏掉最后一处。

1. Tethering APEX 里的 `netbpfload` 会建表并把它固定在 bpffs 上。旧 ELF 加载器和 libbpf 都按同一规则选择类型。在 4.14.186 上，配置表改成两键 HASH，固定前检查键值宽度和容量，再把两个键都初始化成零。
2. loader 自己也会试写一个两元素 ARRAY。只有在 4.14.186 上写键 1 得到 `EINVAL` 时才降为警告，其他错误仍按原逻辑处理。
3. 到了 `netd`，`BpfHandler::init()` 挂好必需的程序、初始化完 map 后，还会**另外建一张表**来检查创建和写入权限。这张临时表原来也是 ARRAY，开头的崩溃就发生在这里。改用 HASH 后，创建或写入失败仍会报错。

补齐第三处后，实机只更新了 `system_b` 和 `vbmeta_system_b` 就能启动。`BpfMap`、`BpfMapRO` 和 JNI 仍按原路径打开 map，`BpfNetMaps`、NetworkStack、TrafficController 和 NetworkStatsService 用的还是同一组数据。

第一次测试还遇到过 Preloader 反复枚举，当时没有跳过 dm-verity 提示。那一段和能连上 ADB 后看到的 netd 崩溃要分开看。旧 `pstore` 里也有 `vold` 挂载时触发的 `ext4_es_cache_extent` BUG，但几次回收的样本哈希相同，不能确定它发生在这次启动中。

## 接口切换和权限问题

### 局域网规则删不掉

切换网络时还遇到了 `ENOSYS`。在 A 槽 Recovery 直接调用 `bpf()`，一项一项试下来，失败的是 LPM 的删除操作。

| 临时 map | 插入 | `GET_NEXT_KEY` | `DELETE_ELEM` | 删除后查询 |
| --- | --- | --- | --- | --- |
| LPM_TRIE | 成功 | `-524` | `-38` | 仍能查到 |
| HASH | 成功 | 成功 | 成功 | `-2` |

原厂内核的 LPM 枚举和删除也分别返回 `-524` 和 `-38`。不能从 Java 抛出的 `ENOSYS` 推断整个系统缺少 `bpf()`，也没法据此判断所有进程的 seccomp 行为。

4.14 对应的旧版 cgroupskb 程序不查这张前缀表，framework 只需要精确增删和遍历。于是 4.14.186 上的 `map_netd_local_net_access_map` 也改用了 HASH。接口切换时可以清理规则了，但 **HASH 做不了最长前缀匹配**。这套内核仍然没有新版的局域网前缀过滤和 bind 限制。

原有的 cgroup ingress/egress、UID owner、流量统计和符合版本条件的网络程序都保留。其他多键 ARRAY（例如 DSCP 策略）仍可能写不进非零下标。

### NetworkStack 打不开 map

`nativeBpfFdGet` 报 `EACCES` 时，SELinux 日志里正好有 `network_stack` 读取配置表被拒的记录。这版内核给 bpffs 统一打了 `fs_bpf` 标签。[补丁 14](patches/14-sepolicy.patch) 给该域增加目录搜索和文件 getattr、read、write 权限，并调整对应的 neverallow 例外。

这个标签比较粗，权限也会覆盖同标签下其他能通过 DAC 检查的文件，map 自身的权限仍然有效。CLAT 改为核对实际标签，属主、模式和对象检查都保留了。NAT64/CLAT 的端到端转发还没有验证。

## B 槽实测

先固定适配过的 vendor，对比旧修改版内核和原厂内核。随后保留原厂内核，把 vendor 也换回原厂镜像。两轮原厂内核测试都连续观察了 907 秒，各采样 89 次。测试时保留了 A 槽和原 B 槽的镜像，没有做三次断电冷启动。

### 启动和稳定性

表里的时间从内核启动开始算。三个 PID 依次对应 `system_server`、`netd` 和 NetworkStack。观察期间各自的 PID 都没变，开机动画已停止，SELinux 为 Enforcing。

| 内核和 vendor | 观察区间 | 三个 PID | 开机情况 |
| --- | --- | --- | --- |
| 旧修改版内核，适配版 vendor | 56–963 秒 | 1207 / 840 / 1649 | 电源键启动一次 |
| 原厂内核，适配版 vendor | 54–961 秒 | 1209 / 840 / 1643 | 正常重启约 37 秒完成 |
| 原厂内核，原厂 vendor | 45–952 秒 | 1197 / 833 / 1726 | 第 27.63 秒检查时已完成启动 |

原厂内核搭配适配版 vendor 时，`vold` 记录了 `Marked slot as booted successfully` 和 `Checkpoint has been committed`。普通 shell 下临时编译的 `bootctl` 拿不到 HAL，没能再从 shell 单独读取成功位。

换回原厂 vendor 后，启动成功位已确认，没有活动检查点。`vold` 复用了 `/metadata/vold/q20_d12_b/key`，用户 0 进入 `RUNNING_UNLOCKED`，共享存储可访问。两轮的四项软件 KeyMint 服务都注册成功。

### 联网限制和流量统计

下面提到的 A、B 是两张**流量统计表**。测试期间设备一直在物理 B 槽。

| 内核和 vendor | 开启拦截后 | 解除拦截后 | 历史 RX / TX，单位为字节 |
| --- | --- | --- | --- |
| 旧修改版内核，适配版 vendor | 测试应用超时，对照进程 HTTP 200 | 恢复 200 | 都为 0，轮换后仍写 A 表 |
| 原厂内核，适配版 vendor | 两轮都无法解析域名，对照均为 200 | 恢复 200 | 6225 → 12451 / 1611 → 3294 |
| 原厂内核，原厂 vendor | 两轮都被拦截，对照均为 200 | 恢复 200 | 6226 → 12451 / 1611 → 3222 |

两轮原厂内核测试中，没声明 INTERNET 权限的应用都无法联网。测试 `OEM_DENY_3` 时，先固定测试应用的后台权限，确认它能访问 HTTPS，再检查规则生效和解除后的结果。适配版 vendor 那轮用的 UID 是 10140，测完已恢复规则并卸载测试包。

### Wi-Fi、热点和没测到的部分

- 适配版 vendor 下，两种内核都测过 Wi-Fi 断开重连、DHCP、DNS、IPv4 HTTPS 200 和休眠唤醒。原厂内核那轮信号约为 −80 dBm 时系统跳过了自动连接，手动重连成功。换回原厂 vendor 后，唤醒时 IPv4 HTTPS 也返回了 200。
- IPv6 HTTPS 没跑通。两轮原厂内核测试都没有 IPv6 默认路由。
- 适配版 vendor 下，两种内核都能让 `ap0` 进入 `TetheredState`。原厂内核测了 WPA2 热点启停，`lastError` 为 0，关闭后 Wi-Fi 恢复。没有接客户端验证上游转发。VPN 没得到用户授权，未建立隧道。
- 旧修改版切换接口时出现 12 条局域网规则清理错误。换原厂内核和新系统镜像后没再看到这类错误，也没看到网络 BPF 崩溃或持续的 bpffs AVC。关热点时出现过 dnsmasq broken pipe 和 ap0 已移除的日志。
- 原厂内核上仍有 sysfs AVC、开机阶段三项 CPU UID BPF 跟踪失败和 lmkd 缺少 memevents ringbuf 的日志。原厂 vendor 那轮没有看到网络 BPF、RPMB 或 vendor 配置相关的 AVC。

## 换回原厂 vendor 后顺带测的项目

按[构建说明](BUILD.md)把五份配置放到 system 后，八处只读挂载都和源文件一致。原厂媒体 XML、Power HAL、场景表和 vendor 策略的摘要也都与原厂镜像一致。前摄方向为 270°。`checkvintf` 用 4.14.186 和实机内核配置检查，返回 `COMPATIBLE`。合并后的 SELinux 策略和上一轮逐字节相同。

### MP2 能解码，按完整格式却找不到解码器

原厂 `OMX.MTK.AUDIO.DECODER.MP2` 还会报 `Unsupported mediaType audio/mpeg-L2`。这次没触发 UBSan 下溢。排查开机循环时，要看警告后面进程有没有退出。

测试音频率 1 kHz，时长 480 ms，采样率 48 kHz，双声道，码率 192 kbps。32 位和 64 位进程都解出了相同的 23040 帧 PCM。最初两个测试程序的断言都失败了，原因是算过零频率时把末尾补的 529 帧零也算进去了。和 FFmpeg 的参考输出对齐后，有效部分是 1 kHz，左右声道相关系数都超过 0.9999999。

两种 ABI 的应用静音跑 `MediaPlayer` 时，都自动选中了原厂组件，`AudioTrack` 各收到 23040 帧。有一次 ALSA 时间戳读取失败，没实际听扬声器。

原厂 OMX 节点没有声明声道范围。按 MIME 选码或调用 `createDecoderByType` 都能成功，但给 `findDecoderForFormat` 传入 48 kHz、双声道时返回 `null`。依赖完整格式预筛选的应用可能跳过这个解码器。原厂 XML 里没有补写未经验证的能力范围。

## 以后升级时怎么复测

更新 QPR 或安全补丁后，先固定新 manifest，在干净的源码树里[重新编译](BUILD.md)。重点核对 map 的 pin 路径、键值宽度、类型和初始化顺序。特别留意旧 cgroupskb 程序有没有开始查询前缀。一旦查了，局域网规则就不能再用 HASH 代替 LPM。

保留一个能回退的槽。开机后核对实际挂载的 Mainline 版本、FCM、BootControl HAL 和启动成功位。用真实应用的 UID 做联网测试，在两次 `dumpsys netstats --poll` 前后分别确认拦截和恢复，查看历史收发计数，再切换接口看清理日志。最后连续观察至少 15 分钟，确认几个服务没有反复重启。

<details>
<summary>补丁来源和当时的取舍</summary>

参考了 [techyminati/fuck-bpf 的 lineage-23.2 分支](https://github.com/techyminati/fuck-bpf/tree/990553ae10efee32d5915c7f098b81a87e76771f)，也对照过 `sixteen-qpr2` 的 `03738dbc3cfd7b0b163e4a1e9a7c0ece39fde999` 和 `seventeen-qpr2` 的 `91ac681019e31bb0ef067b1d8d13f2dd814546c5`，三个分支共 25 个可达提交。上游脚本默认执行 `git am --abort`、`git reset --hard` 和 `git clean -fd`，传 `--mb` 时批量执行 `git am -3`。移植时没有运行它。

[camellia 上的同版移植](https://xdaforums.com/t/rom-16-unofficial-camellia-camellian-lineageos-23-2-09-08-2026.4797310/) 用的是 4.14.357 加 5.10 的 BPF 子系统。它和上游 README 里的启动记录都没覆盖 Q20 的 ARRAY 写入问题。

| 项目 | Q20 采用的改动 |
| --- | --- |
| Connectivity | 参考 0009、0010。补丁 01 按实际 bpffs 标签验证 CLAT，只为 4.14.186 放宽 V 和 25Q2 的内核版本要求。保留加载、挂接和权限错误。 |
| Connectivity 其他补丁 | 没有采用 0001–0008、0011 的空 map、宽松初始化、旧统计等处理，撤掉了早期绕开 LPM 索引和使用 xt_qtaguid 的尝试。0012 的 VPN 热点开关与此无关。 |
| system/bpf、system/netd、DnsResolver | 继续使用平台 loader、libbpf_android、netd 和 NetworkStack 的检测。没有全局忽略加载、cgroup attach 或 DNS helper 错误。 |
| system/core | 05 兼容旧 cgroup 路径，06 等待 TrustKernel 就绪并防止加密初始化失败后格式化原始设备。没有全局关闭 seccomp 或 SELinux。 |
| kernel/configs、hardware/interfaces | 只取 0007 的 Android R 4.14 文件。11 提供 `kernel_config_r_4.14`，12 引用它。FCM 5 最低为 4.14.180。未改内核 .config、放宽 S 要求或引入 4.4、4.9、4.19 矩阵。 |
| frameworks/native、system/apex | 03 在 `epoll_pwait2` 返回 ENOSYS 时回退到 `epoll_wait`，保留超时。13 在 4.14 上使用缓冲 loop I/O。 |

还有两个和网络无关的启动问题。软件 KeyMint 的配套服务曾被拒绝注册，补丁 15、16 配合设备策略和 `device.mk` 提供软件 KeyMint、SecureClock、SharedSecret 和 RKP，仅供调试。`vold` 曾因拒绝原厂 HIDL BootControl 1.1 没写启动成功位，17、18 让客户端接受 1.1，仍然限制 1.2 独有的查询，也不会提前标记成功。

上游提交和作者保留在补丁头里。本仓可以从 `c12972d`、`d240194` 和 `ea1d535` 分别查到 4.14 适配、netd 自检修复和原厂 vendor 支持。实际构建用 [apply-patches.sh](apply-patches.sh) 即可。

如果要对照当时的本地 Android 源码树，以下是各子仓的提交号。它们只用来查旧记录，构建时不用逐个检出。

| 子仓 | 测试时的本地提交 |
| --- | --- |
| Connectivity | `a5816a0`、`ac577e7`（netd 自检） |
| kernel/configs | `42ce765` |
| hardware/interfaces | `3ab2e8f`、`b0bdbc0`、`eb3dd71` |
| frameworks/native | `41829e9` |
| system/apex | `d62f97b` |
| system/extras | `baa2d72` |
| system/core | `320badd678`（原厂 vendor 试验） |
| system/sepolicy | `24ec7c4`、`551634f`、`d07fcad460`（原厂 vendor 试验） |

</details>

<details>
<summary>当时的增量编译命令、镜像校验和 SHA-256</summary>

以下目标要求已有匹配的产品输出，并执行过 `lunch lineage_q20 bp4a userdebug`。默认提取原厂内核。只有复现旧内核时，才给[提取和校验工具](../prebuilts/README.md)同时加 `--d14-kernel`。

```bash
s=out/target/product/q20/system
m "$s/apex/com.android.tethering.capex" "$s/lib64/libboot_control_client.so" \
  "$s/bin/vold" "$s/bin/apexd" "$s/lib64/libgui.so" "$s/lib/libgui.so" \
  "$s/etc/vintf/compatibility_matrix.5.xml" "$s/etc/selinux/plat_file_contexts" \
  "$s/etc/selinux/plat_sepolicy.cil" system_ext_sepolicy.cil \
  system_ext_sepolicy_and_mapping.sha256 q20-software-keymint bootctl
```

20 个补丁在锁定提交的临时 Git 索引里按顺序应用过，并在当时的工作树里做过反向检查。两种内核生成的 boot v2 都通过了打包、签名、DT 表和 ramdisk 检查，指定错误内核模式时校验会失败。实机则沿用了之前能启动的 Q20 boot v2，保留原 ramdisk、内嵌 DT 表和 OrangeFox，只换回原厂内核 gzip 流并重新签名。

第一轮保留原有 product 和适配版 vendor，在非诊断版 system 上更新运行库、KeyMint、策略和摘要、FCM 5、CAPEX 以及对应的 service-connectivity odex/vdex。文件属主、模式和 SELinux 标签保持不变，`bootctl` 单独编译。

解开 `original_apex` 和 `apex_payload.img` 后，逐字节核对了 loader、libnetd_updatable、libnetworkstats、libservice-connectivity 和两个 Connectivity JAR。`e2fsck -fn`、AVB 链及写入后七分区的 SHA-256 均通过。合并旧 vendor 后，严格 neverallow 检查仍有与基线相同的历史冲突，`userdebug` 原有的 `su` 和 `backuptool` 域例外仍在。

原厂内核搭配适配版 vendor 时，运行中的 `libnetd_updatable.so` 和新 APEX 里的文件一致，SHA-256 为 `0d325831d2e0b5e76e12b659cdd7b87e8b5edd0b2f98e2ad976f3153ea73007a`。这次测试的文件摘要如下。

```text
a1fa011eb9dede6e5292d72a70929a131ded14760851d360b6ab75e7868cedc6  boot.img
47b5da11b9b22240f0f83105be1d1e14bc23ec0feb88548fa336870514694749  system.img
305605cac5d265d84fe53e7000c5f731b6d0590192e528941f92e7e385b8ab01  vbmeta_system.img
dcd5ba87200b0f8ce4985b4d25e4b0f3bc3f521225dd3e7fb4da3adaded571cf  com.android.tethering.capex
```

第二轮 OrangeFox 只写了 B 槽下面四项，七分区回读通过。`vendor_b` 的前 416886784 字节和[原厂 vendor 输入](../prebuilts/README.md)一致，剩余空间补零。因此整个分区的摘要与原厂文件不同。

```text
4704a2c525d836b1f5cb2965cedffd9d9796fbfee1fab69d9ff65648432b544a  system.img
d55a67f7bcca08f48e3aefd68f61f6406ef616b17334583d75db870dfea80b41  vendor.img
411da2d0add8c667f82e61cb1d2a5ffe69b3f70c0a448a5acb51134e2fc49971  vbmeta_system.img
133bb21a52e0067f79efc9e2dea8b3a7d234eac6ea12a961c02218903a89bf50  vbmeta_vendor.img
```

</details>

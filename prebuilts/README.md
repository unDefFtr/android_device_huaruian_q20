# prebuilts/ — 从本机只读备份提取的二进制（不入 Git）

本目录用于放置 BoardConfig.mk 引用的 prebuilt 内核/dtbo 产物。**二进制不进 git**
（`.gitignore` 已含 `*.img` / `*.bin`；`Image.gz` 也需自行确认不要提交）。

Phase-1 需要的两个文件（BoardConfig.mk 已引用）：

| 文件 | 来源（实测，只读） | 提取方式 |
|---|---|---|
| `Image.gz` | `backups/boot_a.img` 内偏移 2048、长度 9671351（gzip，`1f 8b`） | 见下方命令 |
| `dtbo.img` | `backups/dtbo_a.img`（dtbo 表 magic `d7b7ab1e`，8 MiB 分区内 total_size 46521） | 直接 `cp backups/dtbo_a.img prebuilts/dtbo.img`（保留 8 MiB 或按 total_size 截断，二者择一需真机构建验证） |

提取命令（只读 `backups/`，只写到本目录；**不要**写 `backups/`）：

```bash
cd ${Q20_WORKSPACE}
source work/phase1/env.sh
# kernel: header v2, kernel file offset = page_size(2048); size=9671351
dd if=backups/boot_a.img bs=1 skip=2048 count=9671351 of=device/huaruian/q20/prebuilts/Image.gz
# dtbo
cp backups/dtbo_a.img device/huaruian/q20/prebuilts/dtbo.img
```

注意：
- boot.img 里的 `dtb` 槽位实测是「1 entry 的 dtbo 表」（entry size 110780 B），
  与独立 `dtbo_a.img`（entry size 46457 B）内容不同。Phase-1 把 `dtbo_a.img` 同时用作
  dtbo 分区来源；boot 的 dtb 槽位如何装配 `TODO(T2/T4)`。
- 这些 prebuilt 只保证 boot/dtbo 镜像结构自洽，不代表 A16 可用性（见 BoardConfig.mk
  Kernel 策略注释与 T5 兼容性结论）。

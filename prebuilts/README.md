# Q20 平台预编译件

平台编译用的三个预编译文件不入库。`Image.gz` 是修正后的内核，`dtb.img` 是 boot v2 内嵌的 MTK DT 表，`dtbo.img` 是独立 DTBO 分区表。

只使用有权使用的原厂 Android 11 UFS 128 GB / Himax 固件。`tools/prepare_prebuilts.py` 校验完整 `boot_a` 和 `dtbo_a` 分区 SHA-256，提取内核、恢复 MTK ALPS05247589 之前的 BPF ARRAY 更新行为，并提取 boot 内嵌 DT 表及独立 DTBO 表。它不读取旧 ROM，不生成或修改可刷 boot，不使用签名密钥。原厂 ramdisk不作为正式 boot 输入。

从设备仓根执行，两个参数为外部文件路径：

```sh
python3 tools/prepare_prebuilts.py "$OEM_BOOT" "$OEM_DTBO"
```

脚本验证适配后的**未压缩内核**与 D14 一致。gzip 字节可能随 zlib 版本变化。Python 3.14 / zlib 1.4 的参考输出：

```text
abfb22c5a29256d04e6ca1b7bd4196d5658b23a3fd615b3ce6e49c0122a4fe93  Image.gz
fdf03933390fb17decb3656fbda2a7bd17db9a06bd5e737df7d8831743f4cf9a  dtb.img
b693160653edf74c4c757c70efeecee1f494bdab60777aa527e34e75430252b8  dtbo.img
```

两份输出不入 Git。重复运行不会覆盖不同内容；切换固件或工具链前另存旧文件。此流程仍依赖 OEM 预编译内核，不是从内核源码构建。

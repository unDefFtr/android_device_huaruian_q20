# Q20 平台预编译件

平台编译用的三个预编译文件不入库。`Image.gz` 是选定的内核，`dtb.img` 是 boot v2 内嵌的 MTK DT 表，`dtbo.img` 是独立 DTBO 分区表。

只使用有权使用的原厂 Android 11 UFS 128 GB / Himax 固件。`tools/prepare_prebuilts.py` 校验完整 `boot_a` 和 `dtbo_a` 分区 SHA-256，提取内核和两张 DT 表。默认保留 D14 历史四字节修改。实测此修改只消除了 ARRAY 写入错误，键 1 的写入仍覆盖键 0。详情见 [BPF 兼容性](../platform/BPF-COMPATIBILITY.md)。

从设备仓根执行，两个参数为外部文件路径：

```sh
python3 tools/prepare_prebuilts.py "$OEM_BOOT" "$OEM_DTBO"
```

测试原厂内核时，在独立检出中给 `prepare_prebuilts.py` 和 `verify_boot.py` 同时传入 `--stock-kernel`。原样提取的 gzip 流 SHA-256 为 `15fb11e7f275585332278b375b13bf383177352a1aedbd91fd6142db9901be71`。该选项不改 DT 表。`verify_boot.py` 校验平台源码生成的 ramdisk，不适用于 OrangeFox 包装镜像。

默认模式验证未压缩内核与 D14 一致。重压缩字节可能随 zlib 版本变化。Python 3.14 / zlib 1.4 的参考输出如下。

```text
abfb22c5a29256d04e6ca1b7bd4196d5658b23a3fd615b3ce6e49c0122a4fe93  Image.gz
fdf03933390fb17decb3656fbda2a7bd17db9a06bd5e737df7d8831743f4cf9a  dtb.img
b693160653edf74c4c757c70efeecee1f494bdab60777aa527e34e75430252b8  dtbo.img
```

重复运行不会覆盖不同内容。切换模式、固件或工具链前另存旧文件。此流程依赖 OEM 预编译内核。

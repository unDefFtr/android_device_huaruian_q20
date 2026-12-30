# 从原厂固件提取内核和设备树

编译 [D14-S 全量 OTA](../platform/BUILD.md) 时，`build_d14s.sh` 会自动做这一步。只想单独编译平台或核对固件时，再手动运行下面的命令。

## 先核对原厂镜像

请使用有权访问的 Q20 128 GB UFS / Himax 版 Android 11 固件。三个变量都指向**完整分区文件**。脚本按内容校验，文件名可以不同。

| 变量 | 原厂分区 | SHA-256 |
| --- | --- | --- |
| `OEM_BOOT` | `boot_a` | `6843ad9dcb985335c2f35af4e5ab74969a14f0aa32b25e62f1f3325d028aed6c` |
| `OEM_DTBO` | `dtbo_a` | `05fc9843c9cb0ba88da2fadae1777e5e1412cdbde4e2c602e504213448b9a472` |
| `OEM_VENDOR` | `vendor_a`（原始 ext4） | `9001ba5eb677284a1240d977b5b07d9b6b8becbc167ee94c48cc90c24da0a1b8` |

## 单独提取

在设备仓根目录运行。提取内核和设备树只用前两个文件，`vendor_a` 由 [prepare_vendor.py](../tools/prepare_vendor.py) 在完整的 Android 源码树里另行处理。

```sh
python3 tools/prepare_prebuilts.py "$OEM_BOOT" "$OEM_DTBO"
```

[prepare_prebuilts.py](../tools/prepare_prebuilts.py) 会把三个文件放到 `prebuilts/` 下。`Image.gz` 是 boot 里原封不动的内核，`dtb.img` 是同一个 boot v2 里内嵌的 MTK 设备树表。`dtbo.img` 则从独立的 `dtbo_a` 分区按表头长度截取，所以它的摘要和完整分区的不同。两张表不能互换。

默认输出的 SHA-256 如下。

```text
15fb11e7f275585332278b375b13bf383177352a1aedbd91fd6142db9901be71  Image.gz
fdf03933390fb17decb3656fbda2a7bd17db9a06bd5e737df7d8831743f4cf9a  dtb.img
b693160653edf74c4c757c70efeecee1f494bdab60777aa527e34e75430252b8  dtbo.img
```

可以重复运行。遇到同名文件但内容不同，或者目标是符号链接，脚本会报 `Refusing to overwrite`。切换内核前先另存旧文件，或换一份干净的设备树。这些文件都不入 Git。

## 什么时候用 `--d14-kernel`

只有要对比旧版 D14 内核时才用。旧补丁改了四个字节，写 ARRAY 的键 1 虽然不再报错，实际却覆盖了键 0。[实机读回结果](../platform/BPF-COMPATIBILITY.md)里能看到区别。当前分支默认用原厂内核，B 槽已经验证过能启动。

在独立的源码树里给 `prepare_prebuilts.py` 和 [verify_boot.py](../tools/verify_boot.py) 都加上 `--d14-kernel`。两张 DT 表保持原样。提取脚本校验的是解压后的内核，验包脚本校验的是 gzip 文件，所以即使内核内容一样，换了 zlib 版本也可能验不过。用 Python 3.14 和 zlib 1.4 得到的历史 gzip SHA-256 是 `abfb22c5a29256d04e6ca1b7bd4196d5658b23a3fd615b3ce6e49c0122a4fe93`。

`verify_boot.py` 还会检查源码编译出的 ramdisk。要在加装 OrangeFox 之前验证 boot。

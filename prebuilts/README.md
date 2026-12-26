平台编译用的两个预编译文件不入库。仅使用合法取得、匹配 128 GB UFS / Himax 固件的分区。`boot.img` 取 `release/inputs.sha256` 对应的适配版（4.14.186，保留 BPF 修复），不是未修正的 OEM 内核。`dtbo.img` 取原厂独立 DTBO 分区头部有效表，不是 boot 内嵌 DT 表。

在设备树根执行：

```sh
mkdir -p prebuilts
dd if="$INPUTS/boot.img" of=prebuilts/Image.gz iflag=skip_bytes,count_bytes skip=2048 count=9674153
dd if="$DTBO" of=prebuilts/dtbo.img iflag=count_bytes count=46521
sha256sum -c <<'EOF'
abfb22c5a29256d04e6ca1b7bd4196d5658b23a3fd615b3ce6e49c0122a4fe93  prebuilts/Image.gz
b693160653edf74c4c757c70efeecee1f494bdab60777aa527e34e75430252b8  prebuilts/dtbo.img
EOF
```

仅构建 D14 发行包无需执行此步骤；OTA 不更新 DTBO。

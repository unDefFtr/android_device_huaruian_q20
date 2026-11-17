# configs/ — vendor 侧配置占位

Phase-1 没有把任何配置 xml 放进设备树，原因：这些文件的**权威来源是 vendor 分区**
（由 T3 从 super 的 vendor_a 基座提取），现在复制一份进设备树会与 vendor 实际内容
产生两份真值，且没有证据表明 LOS 23 需要覆盖。

预期可能需要的（等 T3/T5 结论，届时用 `PRODUCT_COPY_FILES` 指向本目录）：

| 候选 | 为什么可能需要 | 证据来源 |
|---|---|---|
| `audio_policy_configuration.xml` / audio HAL 配置 | MTK vendor audio HAL 的 A11 配置与 A16 framework 期望差异 | TODO(T3/T5) |
| `media_codecs*.xml` | research/a16-los232 报告提到 libmedia_codeclist UBSan 下溢 | TODO(T5) |
| `wifi` 配置（mt6631） | connsys mt6631 的 vendor 配置 | TODO(T3) |
| `thermal`/`power` 配置 | 无迹象表明需要覆盖 | TODO(T1) |

不要在没有证据的情况下往这里塞文件。

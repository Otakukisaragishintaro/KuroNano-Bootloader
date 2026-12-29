# KuroNano Bootloader

**KuroNano 0.11.0** 是面向 nice!nano v2 / nRF52840 的 Bootloader 定制基准版本。它基于 Adafruit nRF52 Bootloader 0.11.0 与 S140 6.1.1，保留 nice!nano 的 UF2 Family ID 和 USB VID/PID，并加入 KuroNano 设备标识、UF2 固件读回限制、APPROTECT，以及双向 Bootloader UF2 更新兼容处理。

> **当前基准：** `v0.11.0`（构建基准提交：`f865c52c7ad54b4c80066903c7c397c21747170c`；本次文档整理后以 `v0.11.0` 分支最新提交为准）。
>
> 此版本已通过 GitHub Actions 编译与静态校验。nice!nano 与 KuroNano 之间的双向实体刷写仍需在真实硬件上验证，不应把 CI 成功等同于硬件验证完成。

## 版本特性

- **硬件目标：** nice!nano v2，Nordic nRF52840。
- **上游基线：** Adafruit nRF52 Bootloader 0.11.0，SoftDevice S140 6.1.1。
- **USB 身份：** VID:PID 为 `239A:00B3`，与原版 nice!nano 保持一致。
- **UF2 Family ID：** `0xD663823C`。
- **UF2 Board ID：** `nRF52840-nicenano`，保留 nice!nano 原始识别信息。
- **设备显示：** USB 产品名称 / BLE 模型名称为 `kuro?nano`，UF2 卷标为 `KURONANO`。
- **双向 Bootloader 更新设计：** KuroNano 生成的 UF2 使用 nice!nano 的 Board ID，使原版 nice!nano 的更新器能够识别；KuroNano 自身则仅关闭 incoming Bootloader image 的 Board-ID 与 VID/PID 相等性检查，以允许接收原版 nice!nano Bootloader。UF2 Family ID、地址范围、UICR Bootloader/MBR 指针及 UF2 block 结构检查仍保留。
- **不导出 CURRENT.UF2：** 虚拟 U 盘不再提供设备 Flash 内容的 `CURRENT.UF2` 读回文件。
- **USB UF2 读回限制：** 对 UF2 固件数据区的 USB 大容量存储读取返回零；写入更新路径保留。
- **APPROTECT：** 构建时启用，并在 Bootloader 首次启动路径中设置 UICR 保护。

## 下载

从本仓库的 [Releases](https://github.com/Otakukisaragishintaro/KuroNano-Bootloader/releases) 页面下载正式版本；CI 构建产物可在 [Actions](https://github.com/Otakukisaragishintaro/KuroNano-Bootloader/actions) 对应运行记录中获取。

每次构建包含同一版本的两种格式：

| 文件 | 用途 |
|---|---|
| `kuro_nano_bootloader-0.11.0_s140_6.1.1.uf2` | 通过 Bootloader 的 UF2 更新流程安装 |
| `kuro_nano_bootloader-0.11.0_s140_6.1.1.hex` | 通过 SWD / 外部编程器完整刷写 |

**UF2 与 HEX 用途不同，不要将 Bootloader UF2 当作普通应用固件 UF2。**

## 刷写前须知

1. 确认目标是 nice!nano v2 / nRF52840 兼容硬件。
2. 保存当前可用的 HEX、UF2 和设备配置；保护启用后，调试恢复可能导致 Flash/UICR 擦除。
3. 首次切换或跨 Bootloader 版本更新前，仔细阅读 [刷写指南](docs/FLASHING.md)。
4. 双向更新兼容是本版本的设计目标；实体设备测试完成前，建议保留 SWD 恢复方案。

## UF2 联合打包器

Windows 图形化打包工具的使用说明见 [KuroNano UF2 联合打包器](docs/UF2_PACKAGER.md)，可将 APP-only UF2 与 Bootloader-only UF2 合并为 FULL UF2；工具不执行设备刷写。

## 构建与开发

- [开发基准与构建说明](docs/DEVELOPMENT.md)
- [版本变更记录](CHANGELOG.md)
- [构建工作流](.github/workflows/build.yml)

后续开发以 `v0.11.0` 基准分支为起点。除非有明确的兼容性需求，不升级 Adafruit 上游版本、不更换 UF2 Family ID、不改变 nice!nano USB VID/PID，也不移除现有保护与验证逻辑。

## 防护边界

- APPROTECT 限制 SWD / 调试访问，不等同于固件加密。
- USB UF2 读回限制与 APPROTECT 是不同层次的保护。
- 本版本**没有实现固件数字签名验证**。关闭 Board-ID 相等性检查不代表关闭 UF2 Family ID、地址范围、UICR 指针或 block 结构验证。
- 保护生效后，使用 CTRL-AP / `nrfjprog --recover` 恢复通常会擦除用户 Flash 和 UICR。执行前必须确认可以接受数据丢失。
- 本项目面向研究和自用硬件。任何刷写操作均由使用者自行确认目标设备与固件版本。

## 上游与许可

本项目以 [Adafruit_nRF52_Bootloader 0.11.0](https://github.com/adafruit/Adafruit_nRF52_Bootloader/tree/0.11.0) 为上游。上游源代码的版权与许可证继续有效；本仓库的定制脚本、构建配置及其许可声明以仓库实际文件为准。分发时请保留上游版权声明并遵守相关许可证。

# kuro?nano Bootloader

**kuro?nano** 是面向 **nice!nano v2（nRF52840）** 的 Bootloader 定制版本。它以 Adafruit nRF52 Bootloader 0.11.0 为基础，使用 S140 6.1.1，保留原版 nice!nano v2 的板级配置、UF2 更新兼容性和正常使用功能，并额外加入 USB 读回限制与 APPROTECT 调试接口保护。

> 本项目不是重新设计一套与 nice!nano 不兼容的 Bootloader。目标是在尽量保持原版使用体验和更新路径的前提下增加防护。

## 主要特性

- **保留原版 nice!nano v2 兼容性**：继续使用原版 nice!nano 的 UF2 Board ID 和 Bootloader 更新识别信息，避免因产品显示名称变化而破坏原版更新匹配。
- **可通过原版 nice!nano UF2 更新流程安装**：固件使用 Adafruit Bootloader 专用 UF2 Family ID（`0xD663823C`），目标仍为 nice!nano v2。
- **不再导出设备自身固件**：隐藏虚拟 U 盘根目录中的 `CURRENT.UF2`，不再将设备 Flash 内容生成并提供为可读取的 UF2 文件。
- **默认启用 USB UF2 数据区读回限制**：USB 大容量存储读取 UF2 固件数据区时返回零；UF2 写入处理路径仍保留，以便正常更新。
- **启用 nRF52840 APPROTECT**：最终 HEX 配置 UICR.APPROTECT；UF2 安装路径也会在新 Bootloader 首次启动时设置保护。
- **设备显示名称**：USB UF2 产品名称和 BLE 模型名称显示为 `kuro?nano`。

## Nordic nRF Connect Programmer 兼容性

USB DFU 使用上游 Nordic/Adafruit SDK 已有的 CDC Serial DFU 数据通道（HCI/SLIP 封包与 DFU 命令处理），不另起一套 Flash 写入实现。为便于 nRF Connect for Desktop → Programmer 识别设备，USB VID:PID 设置为 Nordic nRF52840 USB DFU 常用的 `1915:521F`。

- 进入 Bootloader 后，Programmer 应能识别设备的 USB CDC DFU 接口。
- 在 Programmer 中选择设备，添加面向应用区的 HEX，再点击 Write。
- 不启用固件签名校验；保留 Nordic DFU 协议自身的传输校验和写入流程。
- 该入口与 UF2 / Adafruit Serial DFU 共用现有 Bootloader；不会把 USB CDC Serial DFU 误当作 UF2。
- 本次修改只调整 USB 设备识别 VID/PID，DFU 协议处理仍由上游现有实现负责。必须以实际设备连接 nRF Connect Programmer 完成写入测试后，才能认定端到端兼容。

## 与原版的关系和更新说明

kuro?nano 保留原版 nice!nano 的 UF2 Board ID（`nRF52840-nicenano`）及更新目标配置。设备显示名称改为 `kuro?nano`，不会因此改变板卡身份。

因此，设计目标是可以从原版 nice!nano 的 UF2 Bootloader 更新流程切换到 kuro?nano，同时继续使用面向 nice!nano v2 的固件更新方式。首次切换仍应使用兼容的原版 UF2 更新入口，并确保文件确实针对 nice!nano v2 / nRF52840。

## 固件文件

GitHub Actions 构建产物包含：

- `kuro_nano_bootloader-0.11.0_s140_6.1.1.uf2)：用于 UF2 Bootloader 更新流程。
- `kuro_nano_bootloader-0.11.0_s140_6.1.1.hex)：用于 SWD / 外部编程器完整刷写。

HEX 与 UF2 来自同一次构建，但用途不同。不要把面向 Bootloader 自更新的 UF2 当作普通应用固件 UF2 使用。

## 防护边界与重要警告

- APPROTECT / FORCEPROTECT 用于限制调试端口访问，不是固件加密，也不能保证抵御专业的侵入式物理攻击。
- USB UF2 数据区读回限制与 SWD 调试保护是两层不同机制。
- 本项目保留 UF2 更新能力，但**没有实现固件数字签名验证**。因此它不等于只允许经过授权签名的固件更新。
- 保护生效后，SWD 调试访问会被锁定。通过 CTRL-AP / `nrfjprog --recover` 恢复通常会擦除用户 Flash 和 UICR，可能导致设备内原有固件和数据丢失。
- 刷写前请备份原版固件，并保存对应版本的 HEX / UF2 文件。

## 构建

GitHub Actions 可通过 **Actions → Build kuro?nano bootloader → Run workflow** 手动触发。修改 workflow、scripts 或 README 并推送到 main 也会触发构建。

上游源码固定使用 [Adafruit_nRF52_Bootloader 0.11.0](https://github.com/adafruit/Adafruit_nRF52_Bootloader/tree/0.11.0)，本仓库保存定制脚本和 CI 配置。

## 开源许可

本项目的定制脚本和构建配置请以仓库内 LICENSE 为准。上游 Adafruit Bootloader 保留其原有版权声明和许可证要求；分发时请同时遵守上游项目的许可条款。

# kuro?nano Bootloader

**kuro?nano** 是面向 **nice!nano v2（nRF52840）** 的 Bootloader 定制版本。它以 Adafruit nRF52 Bootloader 0.11.0 为基础，使用 S140 6.1.1，保留原版 nice!nano v2 的 USB 身份、板级配置、UF2 更新兼容性和正常使用功能，并额外加入 USB 读回限制与 APPROTECT 调试接口保护。

> 本项目不是重新设计一套与 nice!nano 不兼容的 Bootloader。目标是在尽量保持原版使用体验和更新路径的前提下增加防护。

## 主要特性

- **保留原版 nice!nano v2 兼容性**：USB 接口描述符、UF2 Board ID 和更新识别信息沿用上游 nice!nano v2 配置；USB VID/PID 使用 Nordic Programmer 的识别值 `0x1915:0x521F`。
- **可通过原版 nice!nano UF2 更新流程安装**：固件使用 Adafruit Bootloader 专用 UF2 Family ID（`0xD663823C`），目标仍为 nice!nano v2。
- **不再导出设备自身固件**：隐藏虚拟 U 盘根目录中的 `CURRENT.UF2`，不再将设备 Flash 内容生成并提供为可读取的 UF2 文件。
- **默认启用 USB UF2 数据区读回限制**：USB 大容量存储读取 UF2 固件数据区时返回零；UF2 写入处理路径仍保留，以便正常更新。
- **启用 nRF52840 APPROTECT**：最终 HEX 配置 UICR.APPROTECT；UF2 安装路径也会在新 Bootloader 首次启动时设置保护。
- **设备显示名称**：USB UF2 产品名称和 BLE 模型名称显示为 `kuro?nano`。USB VID/PID 使用 `0x1915:0x521F` 以匹配官方 Programmer 的 nRF52 USB Serial DFU 识别规则。

## Nordic nRF Connect Programmer 适配状态

当前固件尚未实现 Nordic Open Bootloader 的 USB Serial DFU 对象协议，因此不能宣称已经支持 nRF Connect Programmer 刷写。

Programmer 的设备发现与设备类型识别是两个阶段。当前公开版 Programmer 源码会从 `serialPorts` 读取串口设备的 USB VID/PID，并仅将 Nordic VID `0x1915` 配合受支持的 Serial DFU PID（包括 `0x521F`）识别为 nRF52 USB Serial DFU。原版 nice!nano 的 `0x239A:0x00B3` 可以作为普通 USB/COM 设备被枚举，但不在这组 Serial DFU 识别白名单中。这与“设备能出现在列表中，却显示 No operation possible”相符。

因此，若目标是兼容未修改的官方 Programmer，USB VID/PID 可能需要采用其识别规则；若坚持保留原版 VID/PID，则需要修改 Programmer 的识别逻辑或使用其他连接方式。无论选择哪种设备识别方式，都不能替代 Nordic DFU 协议实现。设备产品显示名称仍应为 `kuro?nano`，与 VID/PID 是彼此独立的字段。

真正的刷写还要求现有 TinyUSB CDC ACM / COM 端口承载 Nordic Serial DFU 的 SLIP 命令、init packet 解析、对象传输、校验和激活流程；不能增加第二套 USB CDC 驱动。

后续按 Nordic 官方 Open Bootloader 的 USB CDC ACM SDFU 行为适配。完成协议移植、CI 编译和实际 Programmer HEX 写入测试前，请勿把当前构建当作已支持 Nordic Programmer 的正式版本使用。

## 与原版的关系和更新说明

kuro?nano 保留原版 nice!nano 的 USB 接口、UF2 Board ID（`nRF52840-nicenano`）及更新目标配置。USB VID/PID 为兼容官方 Programmer 而设为 `0x1915:0x521F`，产品显示名称仍为 `kuro?nano`。仅将产品显示名称改为 `kuro?nano`，不会因此改变 USB 板卡身份。

因此，设计目标是可以从原版 nice!nano 的 UF2 Bootloader 更新流程切换到 kuro?nano，同时继续使用面向 nice!nano v2 的固件更新方式。首次切换仍应使用兼容的原版 UF2 更新入口，并确保文件确实针对 nice!nano v2 / nRF52840。

## 固件文件

GitHub Actions 构建产物包含：

- `kuro_nano_bootloader-0.11.0_s140_6.1.1.uf2`：用于 UF2 Bootloader 更新流程。
- `kuro_nano_bootloader-0.11.0_s140_6.1.1.hex`：用于 SWD / 外部编程器完整刷写。

HEX 与 UF2 来自同一次构建，但用途不同。不要把面向 Bootloader 自更新的 UF2 当作普通应用固件 UF2 使用。

## 防护边界与重要警告

- APPROTECT / FORCEPROTECT 用于限制调试端口访问，不是固件加密，也不能保证抵御专业的侵入式物理攻击。
- USB UF2 数据区读回限制与 SWD 调试保护是两层不同机制。
- 本项目保留 UF2 更新能力，但**不执行固件数字签名验证**。Nordic USB Serial DFU 路径仅使用 INIT 包中的 SHA-256 摘要校验最终镜像完整性，不启用 ECDSA/ED25519 验签，也不要求固件包签名。
- 保护生效后，SWD 调试访问会被锁定。通过 CTRL-AP / `nrfjprog --recover` 恢复通常会擦除用户 Flash 和 UICR，可能导致设备内原有固件和数据丢失。
- 刷写前请备份原版固件，并保存对应版本的 HEX / UF2 文件。

## 构建

GitHub Actions 可通过 **Actions → Build kuro?nano bootloader → Run workflow** 手动触发。修改 workflow、scripts 或 README 并推送到 main 也会触发构建。

上游源码固定使用 [Adafruit_nRF52_Bootloader 0.11.0](https://github.com/adafruit/Adafruit_nRF52_Bootloader/tree/0.11.0)，本仓库保存定制脚本和 CI 配置。

## 开源许可

本项目的定制脚本和构建配置请以仓库内 LICENSE 为准。上游 Adafruit Bootloader 保留其原有版权声明和许可证要求；分发时请同时遵守上游项目的许可条款。

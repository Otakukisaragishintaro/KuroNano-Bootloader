# KuroNano 0.11.0 刷写指南

## 固件格式

- `kuro_nano_bootloader-0.11.0_s140_6.1.1.uf2`：Bootloader UF2 更新镜像。
- `kuro_nano_bootloader-0.11.0_s140_6.1.1.hex`：完整 HEX 镜像，供 SWD / 外部编程器使用。

不要把这两种文件混用。UF2 应通过设备 Bootloader 提供的 UF2 更新入口写入；HEX 应使用与 nRF52840 及目标板相匹配的外部编程器流程。

## nice!nano 与 KuroNano 双向兼容

本版本统一使用 nice!nano 原版 USB VID/PID `239A:00B3` 与 UF2 Family ID `0xD663823C`，并保留 Board ID `nRF52840-nicenano`。

- **nice!nano → KuroNano：** KuroNano UF2 内的 Board ID 与原版 nice!nano 的 USB 身份相同，供原版更新器识别。
- **KuroNano → nice!nano：** KuroNano 自身不再以 Board-ID / VID:PID 相等性作为 Bootloader 镜像拒绝条件，因此可接收原版 nice!nano Bootloader 镜像。

KuroNano 仅移除了这一项 Board-ID 相等性检查。UF2 Family ID、目标地址范围、UICR Bootloader/MBR 指针及 UF2 block 格式验证仍然保留。

**注意：** 上述是固件逻辑与 CI 静态验证结果。请在实体硬件上分别验证两个方向；在硬件验证完成前保留 SWD 恢复能力和备份。

## APPROTECT 风险

本构建默认启用 nRF52840 APPROTECT，并在首次启动路径中写入 UICR。它会限制 SWD 调试访问。通过 CTRL-AP / `nrfjprog --recover` 恢复通常会擦除用户 Flash 与 UICR，可能造成设备固件和数据丢失。

## 推荐流程

1. 先备份设备当前固件和必要配置。
2. 确认固件确实适用于 nice!nano v2 / nRF52840。
3. 选择正确格式与刷写入口，不要将 UF2 与 HEX 当作可互换文件。
4. 首次刷写后检查 USB 设备枚举、UF2 卷标及正常启动。
5. 再单独进行反向 Bootloader 更新验证。
6. 测试失败时停止重复写入，保留日志并使用预先准备的恢复路径。

## 已知限制

- CI 成功只代表构建和静态检查通过，不代表实体设备已完成双向刷写验证。
- 本版本不实现固件数字签名验证。
- APPROTECT 不提供固件加密，也无法防御所有物理攻击。

# KuroNano Bootloader 0.11.0

## 版本基线
- Adafruit nRF52 Bootloader 0.11.0
- SoftDevice S140 6.1.1
- Target: nice!nano v2 / nRF52840

## 兼容性与身份
- USB VID:PID: 239A:00B3（与原版 nice!nano 一致）
- UF2 Family ID: 0xD663823C
- UF2 Board ID: nRF52840-nicenano
- USB/BLE 显示名称：kuro?nano
- UF2 卷标：KURONANO
- KuroNano 端仅禁用 incoming Bootloader image 的 Board-ID / VID:PID equality check；UF2 Family ID、地址范围、UICR 指针与 block 结构检查保留。
- 设计目标为 nice!nano 与 KuroNano 之间双向 Bootloader UF2 更新。

## 保护
- 不导出 CURRENT.UF2。
- USB UF2 固件数据区读回限制保留。
- nRF52840 APPROTECT 默认启用，并在首次启动路径写入 UICR。
- 本版本未实现固件数字签名验证。

## 验证状态
GitHub Actions 构建及静态校验通过。双向实体设备刷写尚待实际硬件验证。刷写前备份固件；APPROTECT 生效后执行 recover 通常会擦除用户 Flash 与 UICR。

## 发布说明
本次发布由仓库默认分支的 KuroNano 0.11.0 基准构建流程生成。

## 文件
本 Release 附带完整 HEX 与 Bootloader 更新 UF2 两种格式。两者用途不同，请按刷写指南选择。

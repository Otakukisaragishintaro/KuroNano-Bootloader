# Changelog

## KuroNano 0.11.0 — 2026-12-30

- 以 Adafruit nRF52 Bootloader 0.11.0 / S140 6.1.1 为固定上游基线。
- USB VID/PID 与 nice!nano 统一为 `239A:00B3`。
- 保留 UF2 Family ID `0xD663823C` 和 Board ID `nRF52840-nicenano`。
- KuroNano updater 仅关闭 incoming Bootloader 镜像的 Board-ID / VID:PID 相等性检查，以支持双向 Bootloader UF2 更新。
- 保留 UF2 Family ID、地址范围、UICR 指针和 block 结构验证。
- 保留 KuroNano 产品名称与 `KURONANO` 卷标。
- 禁止导出 `CURRENT.UF2`。
- 启用 APPROTECT 构建默认值与首次启动 UICR 保护。
- GitHub Actions 构建与静态校验通过；实体设备双向刷写验证仍待完成。

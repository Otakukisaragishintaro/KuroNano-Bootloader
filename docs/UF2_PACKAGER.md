# KuroNano UF2 联合打包器

Windows 图形化小工具，用于将一份 APP-only UF2 与一份 Bootloader-only UF2 合并为一份 FULL UF2。它调用仓库中的 `build_combined_uf2.py`，不另行实现或改变 UF2 合并算法。

## 使用

1. 下载并运行 `KuroNano-UF2-Packager.exe`（无需单独安装 Python）。
2. 选择 APP-only UF2。
3. 选择 Bootloader-only UF2。
4. 选择输出位置，默认文件名为 `KuroNano_FULL.uf2`。
5. 点击“开始打包”。成功后会显示数据块数量与文件大小。

程序只负责生成 UF2 文件，不连接设备，也不会执行刷写。

## 校验与兼容性

打包器沿用已实机验证的合并格式：APP 数据块在前、Bootloader 数据块在后；保留各块 Family ID，并将 `blockNo` 重新编号为连续的全局序列，统一 `numBlocks`。输入文件会经过 UF2 魔数、块完整性、Family ID、地址范围、Bootloader UICR 和 staging 区冲突校验。官方 Bootloader UF2 中合法的 MBR 区域块会被保留，以满足完整 block 计数。

**联合升级不是掉电原子事务。** 实际刷写时，传输未完成前不要断电或拔线。打包器不会判断 APP 与 Bootloader 是否来自同一固件版本；请自行确认版本与硬件布局匹配。

## 从源码运行

需要 Python 3.10 或更新版本：

```bash
python scripts/kuronano_uf2_gui.py
```

命令行打包器仍可单独使用：

```bash
python scripts/build_combined_uf2.py APP.uf2 BOOTLOADER.uf2 -o KuroNano_FULL.uf2
```

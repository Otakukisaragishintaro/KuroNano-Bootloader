# KuroNano 0.11.0 开发基准

## 唯一基准

后续开发从 `v0.11.0` 基准分支开始。当前上游基线固定为：

- Adafruit nRF52 Bootloader：`0.11.0`
- SoftDevice：`S140 6.1.1`
- Board：`nice_nano`
- UF2 Family ID：`0xD663823C`
- UF2 Board ID：`nRF52840-nicenano`
- USB VID:PID：`239A:00B3`

构建使用 GitHub Actions，从固定上游 tag 检出源码，再应用仓库内的最小定制脚本。不要把上游源码副本或本地构建目录提交进仓库。

## 定制脚本

| 脚本 | 职责 |
|---|---|
| `scripts/patch_minimal_identity.py` | 设置 KuroNano 显示名称与卷标，同时保留 nice!nano USB 身份 |
| `scripts/remove_current_uf2_export.py` | 移除 CURRENT.UF2 设备固件导出 |
| `scripts/enable_approtect_runtime.py` | 配置 APPROTECT 首次启动保护 |
| `scripts/disable_bootloader_board_id_check.py` | 只禁用 Bootloader 镜像的 Board-ID / VID:PID 相等性拒绝检查 |
| `scripts/finalize_hex.py` | 完成 HEX 输出与 UICR 保护配置 |

## 安全与兼容性不变量

后续修改必须保留以下约束，除非先明确讨论并更新文档：

1. USB VID/PID 固定为 `239A:00B3`。
2. UF2 Family ID 固定为 `0xD663823C`。
3. UF2 Board ID 保持 `nRF52840-nicenano`。
4. KuroNano 产品名为 `kuro?nano`，卷标为 `KURONANO`。
5. 不生成 `CURRENT.UF2`。
6. APPROTECT 构建默认开启，首次启动设置路径保留。
7. 只关闭 incoming Bootloader image 的 Board-ID / VID:PID equality check；不得顺带移除 UF2 Family ID、地址范围、UICR 指针和 block 结构检查。
8. 每次变更必须通过 CI 构建和静态验证；涉及更新兼容性的变更还必须做实体设备测试。


### GhostFAT 固件读回隔离与写入布局

`remove_current_uf2_export.py` 不会从 `info[]` 删除第三个布局槽。该槽保留 `NUM_FILES`、`UF2_FIRST_SECTOR` 和 FAT 链计算所依赖的原始编号，但根目录枚举只显示 `INFO_UF2.TXT` 与 `INDEX.HTM`。这样不会把 UF2 数据区前移并覆盖 `INDEX.HTM` 的簇。

`read_block()` 仍先将返回扇区清零，只复制两个静态信息文件；原本从应用 Flash 即时生成 UF2 数据的分支已移除，因此应用固件数据区读取结果为全零。MSC 写入回调 `tud_msc_write10_cb()` 仍按原始 LBA 调用 `write_block(lba, ...)`，APP UF2 的 Family ID、地址范围和 Flash 写入校验路径不因隐藏读回而改变。

CI 会检查隐藏槽、原始 FAT/UF2 起始簇公式、根目录过滤条件、零填充读回，以及 MSC 写回调到 `write_block()` 的映射。CI 通过仍不等于实体设备刷写测试通过。

## 构建

在 GitHub Actions 页面运行 **Build KuroNano Bootloader 0.11.0**，或向 `main` / `v0.11.0` 分支推送构建相关文件变更。成功构建应只产出一份 HEX 和一份 UF2。

## 版本策略

- 以本基准作为后续开发起点，不再从早期试验分支或过时构建脚本继续叠加。
- 新功能以独立、可审查的提交加入；每个稳定版本使用单独 tag 和 Release。
- 不通过删除 Git 历史来清理试验过程；历史保留用于追溯，过时的 Actions workflow 与 artifacts 应单独清理。

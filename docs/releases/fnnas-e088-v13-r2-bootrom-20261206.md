# 鸿合 E088 飞牛 0701 全盘救援镜像

适用于鸿合 E088 RK3588、三星 14910 MiB eMMC。交流与刷机反馈 QQ 群 **813788753**。

| 文件 | 用途 |
| --- | --- |
| `fnnas-honghe-e088-v13-r2-bootrom-emmc-14910MiB.img.gz` | 完整 eMMC 镜像。解压后的 `.img` 为 15,634,268,160 字节。 |
| `rk3588_spl_loader_v1.08.111.bin` | Maskrom 临时通信 Loader，已在本板实测 eMMC 读写。 |
| `e088-fnnas-ram-loader.bin` | 已装 v13 r2 的 USB RAM 临时启动包。 |
| `SHA256SUMS` | 同时校验压缩包、解压后的镜像和两个 Loader。 |

刷机前备份 eMMC。进入 Maskrom 后临时加载 `rk3588_spl_loader_v1.08.111.bin`，用 `rfi` 核对 `SAMSUNG`、`30535680` 扇区，再把解压后的 `.img` 写入 LBA `0`。Windows 和 Linux 步骤见 [刷机指南](https://github.com/pingpongcult/honghe_rk3588/blob/main/FLASH_GUIDE.md#当前-e088-直刷流程)。

镜像以干净的 v13 r2 为基础，合入已通过断电冷启动的 E088 BootROM 引导区，并把备用 GPT 移至此容量的物理盘尾。内核为 `6.18.18.c1145-trim`。已验证镜像主备 GPT、引导区字节、根文件系统结构、压缩往返和 SHA-256。首次启动会生成机器 ID，SSH 启动时会生成设备自己的主机密钥。实机验收覆盖同一引导区的定点修复后断电冷启动与 Web；本成品尚未做整盘重刷后的首次启动。

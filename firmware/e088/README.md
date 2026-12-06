# 鸿合 E088 Maskrom Loader

适用本工程实测的鸿合 E088 RK3588。刷机与问题反馈 QQ 群 **813788753**。

| 文件 | 操作与实机结果 |
| --- | --- |
| [`rk3588_spl_loader_v1.08.111.bin`](rk3588_spl_loader_v1.08.111.bin) | **全盘直刷时使用。** `rkdeveloptool db` 临时加载后可识别三星 30,535,680 扇区 eMMC。已完成全盘读取、引导区写入与回读。后续用 `rfi`、`rl` 或 `wl` 操作 eMMC。 |
| [`e088-fnnas-ram-loader.bin`](e088-fnnas-ram-loader.bin) | **飞牛 v13 r2 应急启动。** `rkdeveloptool db` 加载后自动从盘上读取 `6.18.18.c1145-trim` 内核和鸿合 DTB，已实测进入飞牛并访问网页。 |

`rk3588_spl_loader_v1.08.111.bin` 来自工程已实测的 Rockchip RK3588 Loader。RAM 应急包基于 U-Boot v2026.10、DDR v1.08 与 BL31 v1.48，使用 E088 的 UART2 M1，串口为 1500000 8N1、关闭流控。RAM 应急包绑定 v13 r2 的内核和 DTB，其他版本应使用配套引导。

校验见 [`SHA256SUMS`](SHA256SUMS)。完整 `.img` 与升级说明位于 [GitHub Releases](https://github.com/pingpongcult/honghe_rk3588/releases) 和 [刷机指南](../../FLASH_GUIDE.md)。

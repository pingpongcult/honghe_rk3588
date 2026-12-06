# 鸿合 E088 飞牛 ARM 1.2.1011 适配预发布

这是鸿合 E088 的全盘直刷实验版。交流与刷机反馈 QQ 群 **813788753**。日常救援优先使用 [0701 救援版](https://github.com/pingpongcult/honghe_rk3588/releases/tag/fnnas-e088-v13-r2-bootrom-20261206)。

- 底包来自 [飞牛 ARM 官方下载页](https://fnnas.com/download-arm) 的 Orange Pi 5 Plus 版 `1.2.1011`，发布时间 2026-11-16，构建号 `3132`。官方压缩包 MD5 为 `ef054e2f46840c7ab43efa559eedf38c`，已核对。内核为 `6.18.18.c1202-trim`。
- 适配包含鸿合板级 DTB、eMMC Btrfs 根、双网口 DHCP 主备、模拟音频和 Mali 用户态。BOOT 的 `boot.scr` 指向这一版配套内核与 DTB。复用 0701 已冷启动验收的 BootROM 引导区。
- 已完成适配构建、ext4 和 Btrfs 结构检查、主备 GPT 校验、引导区及分区内容核对、压缩往返校验。当前发布证据为离线验证，1.2.1011 尚未在 E088 上执行整盘刷写与首次启动验收。

下载 `fnnas-honghe-e088-v14-arm-1.2.1011-bootrom-emmc-14910MiB.img.gz` 和 `SHA256SUMS`，校验压缩包和解压后的镜像。此镜像只用于三星 30,535,680 扇区 eMMC，解压大小 15,634,268,160 字节。先备份，Maskrom 中临时加载 `rk3588_spl_loader_v1.08.111.bin`，再把 `.img` 写入 eMMC 的 LBA `0`。详细步骤见 [刷机指南](https://github.com/pingpongcult/honghe_rk3588/blob/main/FLASH_GUIDE.md#当前-e088-直刷流程)。

独立构建配置为 `configs/fnnas/arm-1.2.1011.json`。适配构建后运行 `builds/fnnas/src/package_e088_direct_image.sh`，传入已适配的 `.img`、已验证的 E088 引导区和新输出 `.img` 路径。脚本固定校验引导区 SHA-256，移置 GPT 并逐字节比较保留区与两个分区。

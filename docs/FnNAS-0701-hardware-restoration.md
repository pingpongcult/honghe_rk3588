# FnNAS 0701 硬件修复与实机验证

更新日期：2026-10-20。实机为鸿合 E088 RK3588，内核 6.18.18.c1145-trim。当前实机从 v11 启动并在线安装下述修正；v12 将这些修正固化为新镜像。v12 完整镜像尚未重新烧录验收，不能把在线验证替代整镜像首启测试。

## 实测结果

| 项目 | 实际结果 | 验证边界 |
| --- | --- | --- |
| 前置 USB Host 上方第一口 | 5000M，16MiB 原始设备只读通过 | SS Hub Port3 |
| 前置第二口 | 5000M，16MiB 原始设备只读通过 | SS Hub Port4 |
| 前置第三口 | 5000M，16MiB 原始设备只读通过 | SS Hub Port2 |
| CPU 调频 | schedutil；负载下 A55 1.8GHz、A76 2.4GHz，卸载后回到 1.008/1.2GHz | 14秒负载测试最高41.615°C，不是长期压力测试 |
| Mali OpenCL | Mali-G610，65536个浮点元素实际内核运算及读回通过 | OpenCL 3.0，明确选择 GPU 设备 |
| Mali GLES | Mali-G610，GLES 3.2，离屏渲染及像素读回通过 | 无显示接管；不代表所有桌面应用默认使用硬件加速 |
| 初始化后重启 | DHCP 192.168.1.10、SSH、/data 自动挂载、GPU 测试恢复 | 两次重启已验证，boot_id 改变 |
| 风扇 | 周期服务 active/running，重启计数0；255→140→低温0 | 内核温控保留；测速信号仍未验证 |
| Vulkan | 当前仍为软件 llvmpipe | 本次库不提供 Vulkan，未声明修复 |

U盘为 TWSC 31c0:1234。16MiB 读取约9.45MB/s，是这只U盘的短读结果，不能用它代表 USB3 总线吞吐；最初256MiB测试超时，不能算通过。测试未格式化、未写入用户分区。

**已知热重启问题：**这只U盘保持插入时，热重启后可能枚举到 USB2 480M；USB3 Hub 仍为5000M，重新插拔后U盘可到5000M。尚未完成其他USB3设备和断电冷启动对照。没有加入启动时强制断电/重置已挂载存储的脚本。

前置 OTG、后置 OPS USB 的实体映射和数据传输尚未验证。当前 USB0 固定 host 是排查时的配置，不等于原厂 OTG 双角色已恢复。音频与 HDMI 输入在 Ubuntu 上的验收不能移用到 FnNAS。

## USB 链路原理

前置三口的 RTS5411 Hub，其 SuperSpeed 上游实际是目标 DTB 的 `/usb@fcd00000`，使用 `/phy@fee20000`。供体镜像该控制器关闭；只启用 `fc000000` 并不能修复前置三口。v12 在目标原生绑定上启用 fcd00000/fee20000，保留 FnNAS 内核的 clocks、resets、GRF 与 PHY 参数。

另一组 USBDP：PHY0 去掉供体 Type-C mode/orientation switch、SBU GPIO和图连接，USB0 为 host/super-speed；按原厂未连接拓扑关闭 PHY1，USB1 保留 USB2 peripheral/high-speed。没有把 Ubuntu DTB 的数字 phandle 或时钟ID直接复制进来。

上游参考：[Linux 6.18 USBDP驱动](https://github.com/torvalds/linux/blob/v6.18/drivers/phy/rockchip/phy-rockchip-usbdp.c)、[设备树绑定](https://github.com/torvalds/linux/blob/v6.18/Documentation/devicetree/bindings/phy/phy-rockchip-usbdp.yaml)。实机结果优先于仅依据节点 status 推断。

## eMMC 根分区与数据盘

0701没有initramfs，内核必须内建 MMC、MMC_BLOCK、MMC_SDHCI、MMC_SDHCI_OF_DWCMSHC、BTRFS_FS。FnNAS初始化后观察到GPT分区GUID改变，旧 root=PARTUUID 会让后续启动等待不存在的标识。

构建先验证 `/aliases/mmc0=/mmc@fe2e0000`，使用 `root=/dev/mmcblk0p2 rootfstype=btrfs rootwait`。该方案只针对板载eMMC，不是通用SD/NVMe方案。根fstab保留匹配的文件系统UUID，已有初始化后重启成功证据。

SATA /data 按 UUID `76da69fd-8828-4c8f-8bc5-dd368bfb0fe2` 挂载。插入USB存储后，SATA可能从 /dev/sda 变为 /dev/sdb；禁止据设备字母猜测硬盘身份。所有测试保留原有SATA数据。

## Mali 用户态安装与使用

FnNAS提供g18p0内核Mali驱动，但原镜像用户态仅有Mesa，最初Vulkan显示llvmpipe，OpenCL没有平台。采用维护者提供的 [libmali-g610-x11 1.0.5-2 ARM64包](https://ppa.launchpadcontent.net/jjriek/panfork-mesa/ubuntu/pool/main/libm/libmali-dri2to3/libmali-g610-x11_1.0.5-2_arm64.deb)。

包SHA256：`44418282a5aa2ac096d37b2c5ca6e29b1100348fb1c3a4d6c48036f76c5f582f`。

包内实际UMD为 g13p0-01eac0，与内核g18p0版本不同；兼容性依据本机计算/渲染测试，不声称版本完全匹配。保留FnNAS自带固件。

`install_fnnas_mali.sh`先验证摘要及arm64架构，仅解包，不执行deb维护脚本，不向Debian添加Ubuntu PPA。库放 `/opt/honghe/libmali`，系统Mesa不替换；OpenCL通过 `/etc/OpenCL/vendors/honghe-mali.icd` 注册。包来源、版本、摘要写入 `/etc/honghe/mali-runtime.json`，版权随库保存。需要遵守包内版权文件的再分发条款。

```sh
sudo honghe-gpu-check                  # OpenCL计算与GLES离屏读回
sudo honghe-gpu-check --api opencl
sudo honghe-gpu-check --api gles
honghe-mali YOUR_APPLICATION           # 仅此进程优先使用私有GLES/GBM库
```

系统Vulkan不注册虚假的Mali ICD；该blob没有Vulkan入口。本次没有验证Vulkan、硬件视频编解码或NPU应用。

## 一键构建与交付

```powershell
.\Build-FnNAS.ps1 -Version v12_fnos0701_hardware -Config configs/fnnas/build.json
```

默认仅使用 `builds/fnnas/src`。Ubuntu稳定源、锁文件和Armbian流程保持隔离。构建记录所有资产、原镜像、bootloader及Mali包摘要。Mali包不存在时使用配置中的HTTPS地址下载到缓存，摘要匹配后才原子写入；损坏缓存会报错。

v12包含三口USB3控制器修正、调频/Mali恢复、私有GPU用户态、周期风扇与DHCP。屏蔽供体pwm-fancontrol，保留内核thermal cooling-maps。正常构建关闭Plymouth和诊断心跳，不带initcall_debug/udev调试刷屏。历史排查配置单独保留。

成品、SHA256、构建日志和传输报告位于 `output/fnnas`；DTS/DTB归档在 `dts/fnnas/dts-fnnas-6.18-v12_fnos0701_hardware`。默认原始SSH传输，避免单核压缩/解压开销；下载后验证长度与完整SHA256。

## 证据文件

- `log/validation/fnnas-v11-usb3-replug.txt`、`fnnas-v11-usb3-port2-test.txt`、`fnnas-v11-usb3-port3-test.txt`：逐口5000M与只读测试。
- `log/validation/fnnas-v11-cpufreq-load.json`：频率与温度。
- `log/validation/fnnas-mali-installed-verification.txt`：私有安装后的GPU计算/渲染。
- `log/validation/fnnas-v11-final-reboot-before.txt`、`fnnas-v11-final-reboot-after.txt`：移除诊断参数后的重启及GPU复测；后者也记录U盘回落480M现象。
- `output/fnnas/build-v12_fnos0701_hardware.log`：离线Btrfs元数据、ext4、引导区读回、设备树及脚本配置验证。Btrfs check不是全盘文件数据校验。

成品 SHA256：`5e61d08f4c60c503036fa8a766bf31f06e0b0590f229ef65952efc1b0d918b88`。3,859,808,256字节，原始网络下载33.56秒，115.0MB/s，完整SHA256校验2.75秒；本地主备GPT CRC与分区表一致性通过。

## 后续音频与存储更新

模拟音频已在FnNAS上完成左右耳听音验收，详见 [ES8336音频修复](FnNAS-0701-analog-audio.md)。用户随后把SATA初始化为飞牛存储池，当前挂载点为/vol1；上文/data裸ext4测试是之前布局的历史结果。v13默认不写入旧SATA UUID。

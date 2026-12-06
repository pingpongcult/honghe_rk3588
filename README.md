# 鸿合 HiteVision RK3588 OPS 镜像工程

本工程从配套内核的基础镜像生成适配鸿合 E088 的完整 eMMC 镜像，保留原厂签名 Loader、U-Boot 和 Trust，IPv4 地址由 DHCP 自动获取。构建在 `yan@192.168.1.109` 执行，Windows 为上传、下载与校验入口。

交流与刷机反馈 QQ 群 **813788753**。

## E088 直刷与救援下载

- [0701 全盘救援镜像](https://github.com/pingpongcult/honghe_rk3588/releases/tag/fnnas-e088-v13-r2-bootrom-20261206) 提供完整 `.img.gz` 和 SHA-256。解压后写入 eMMC 的 LBA `0`，会覆盖原 eMMC 分区和文件。先备份并确认刷写目标。
- [飞牛 ARM 1.2.1011 全盘适配预发布](https://github.com/pingpongcult/honghe_rk3588/releases/tag/fnnas-e088-v14-arm-1.2.1011) 使用 2026-11-16 官方 Orange Pi 5 Plus 底包和 `6.18.18.c1202-trim`。已完成 E088 适配与离线验证，整盘刷写后的首次启动待上板验证。
- [实测通信 Loader `rk3588_spl_loader_v1.08.111.bin`](firmware/e088/rk3588_spl_loader_v1.08.111.bin) 用于 Maskrom 临时加载及读写 eMMC，已在三星 30,535,680 扇区 eMMC 上验证。
- [飞牛 v13 r2 RAM 应急启动包](firmware/e088/e088-fnnas-ram-loader.bin) 用于临时启动盘上已有的飞牛系统。刷机步骤和两类文件的用途见 [刷机指南](FLASH_GUIDE.md) 和 [Loader 清单](firmware/e088/README.md)。

## FnNAS 当前版本（2026-10-20）

当前正常构建使用 `configs/fnnas/build.json`，版本 `v13_fnos0701_audio_native_storage_r2`。eMMC启动不依赖SATA UUID：未初始化盘可在系统启动后通过飞牛网页配置；此场景尚未单独实机验收。数据盘由飞牛存储池管理，默认不挂旧的/data。

音频双耳播放、CPU调频、Mali OpenCL/GLES及三个前置USB Host插拔测试已有实机证据；新完整v13镜像仍待重新刷机首启验证。USB盘热重启可回落480M、Vulkan/NPU/OTG/HDMI输入等边界见排查手册，不将历史Ubuntu结果算作FnNAS验收。

### E088 冷启动故障记录（2026-12-06）

飞牛 v13 r2 的网页与 SSH 随 eMMC 冷启动失败而不可达。旧 SPL 停在 `Ram size: f0000000`。修复错位覆盖并回读验证后，停点仍可复现。经 USB Maskrom 临时启动适配后的 U-Boot，已从同一块 eMMC 加载原有飞牛内核和 DTB，进入系统并通过 DHCP 获得 `192.168.1.10`，网页 `5666` 返回 HTTP 200。后续关机是手动触发。

第二版定点修复让 BootROM 预加载 SPL 和 FIT，绕过 SPL 阶段的 MMC 读取。已通过 eMMC 软重启及拔掉 OTG 后的断电冷启动，网页均返回 HTTP 200。修复范围为 LBA `0x40–0x5fff`，附原区回滚文件，主 U-Boot 优先执行系统维护的 `boot.scr`。现场步骤、冷启动验收和防复发规则见 [E088 冷启动故障与恢复](docs/FnNAS-porting-troubleshooting.md#2026-12-06e088-冷启动停在-spl)。

- [fnOS移植问题与排查手册](docs/FnNAS-porting-troubleshooting.md)
- [FnNAS一键构建方法与镜像原理](docs/FnNAS-build-principles.md)
- [v13产物、输入摘要与验收边界](docs/releases/fnnas-v13-validation.json)

## 适配与维护文档

- [Ubuntu、FnNAS 与 Armbian 对比](docs/Ubuntu-FnNAS-Armbian-comparison.md)
- [109 磁盘核对与清理建议](docs/Server-109-disk-audit.md)
- [FnNAS 原始镜像直传、耗时与校验](docs/FnNAS-image-transfer.md)
- [FnNAS 0701：CPU/Mali、USB拓扑恢复与eMMC重启定位](docs/FnNAS-0701-hardware-restoration.md)
- [Armbian 独立构建说明](docs/Armbian-build.md)
- [Armbian 预装应用、Docker 加速、NTFS 外置盘与软路由](docs/Armbian-default-apps-Docker-and-storage.md)
- [Ubuntu 与 Armbian：构建方法、源码与 APT、启动和设备树原理](docs/Ubuntu-Armbian-build-methods-and-principles.md)

## 独立构建入口

Ubuntu 稳定版已冻结到验证过的 v16_dhcp 源码。FnNAS 使用独立源码、配置、服务器工作目录和输出目录，后续实验只修改 FnNAS。

```powershell
python -m pip install -r requirements.txt
.\Build-Ubuntu.ps1 -Version ubuntu_stable_01
.\Build-FnNAS.ps1 -Version fnnas_test_01
.\Build-Armbian.ps1 -Version armbian_test_01
```

密码通过交互输入或当前进程的 HONGHE_SSH_PASSWORD 提供，不存入配置。

| 项目 | Ubuntu 稳定版 | FnNAS 实验版 |
| --- | --- | --- |
| 源码 | builds/ubuntu/src | builds/fnnas/src |
| 配置 | configs/ubuntu/stable.json | configs/fnnas/build.json |
| 本地镜像 | output/ubuntu | output/fnnas |
| DTS/DTB | dts/ubuntu | dts/fnnas |
| 服务器工作目录 | project/ubuntu-stable | project/fnnas-experimental |
| 服务器镜像目录 | output/ubuntu | output/fnnas |

Ubuntu 构建前验证 stable-lock.json 中的源码哈希，改动会拒绝构建；两个入口均拒绝使用另一系统的配置。旧 Build.ps1 仍可通过 -Distro 调用各自入口。旧 output/ip105 和历史 runs 保留，新入口的 FetchOnly 查询新目录，下载旧版本应使用历史清单。

FnNAS 自动诊断使用 configs/fnnas/automatic-diagnostics.json，仅用于排查，主动停在 initramfs，不会显示 NAS 登录界面。离线校验通过不代表已完成实机验证。

原共用代码归档于 scripts/archive/shared_build_legacy_20261011；通用远程与差分工具位于 scripts/06_remote_tools。基础镜像和原厂备份只读复用，各次构建生成独立版本，不覆盖已有镜像。Ubuntu等配置可按UUID挂载SATA；当前FnNAS默认不写数据盘挂载，由飞牛管理存储池。构建不格式化硬盘。

Armbian 是第三条独立实验流水线：`builds/armbian/src`、`configs/armbian/build.json`、`output/armbian`、`dts/armbian`；服务器使用 `project/armbian-experimental`。采用官方 vendor 6.1 分支生成配套内核和 DTB，再适配鸿合并恢复原厂引导。该目标仍需实机验收，不能直接套用 Ubuntu 已验证结果。

首个 Armbian 镜像 `output/armbian/armbian_honghe_rk3588_bookworm_vendor_a02_vendor.img` 已完成构建、下载和完整 SHA-256 校验，内核为6.1.172-vendor-rk35xx；GPT、ext4及原厂引导区离线检查通过。尚待上板验证，首次登录遵循 Armbian 默认流程，详见独立构建说明。

## 已验证硬件与待验证项

| 功能 | 当前实机结果 |
| --- | --- |
| Ubuntu 启动、HDMI 输出、调试串口 | 已验证 |
| 上方 / 下方前置网口 | 均已验证千兆链路和 ping；bond0 主备共用 DHCP 地址 |
| SATA 1TB 硬盘 | SMART 通过，`/data` 自动挂载及读写通过，原有数据保留 |
| 风扇 PWM | 用户确认转速变化；内核自动温控，测速回读仍为 0 |
| 3.5mm 模拟音频播放 | 用户确认耳机测试音；原厂固件使用 ES8316 驱动绑定 |
| HDMI 输入 | 前置 LT6911UXC 输入 1080p60 已验证；H.264 1080p30 录像及截帧通过，HDMI 双声道录音及 AAC 同步封装通过 |
| DB9 COM | UART7 `/dev/ttyS7` 驱动已启用；实际收发和电气类型待实测 |
| PoE 供电、OPS 80Pin 信号 | 未实测；网口通信正常不代表 PoE 供电已验证 |

前置 HDMI1.4 输入与 HDMI2.1 输出是不同功能。后置 OPS 还带 HDMI 输入/输出、网口、USB 和 TTL；板上原生 HDMI RX 与前置 LT6911UXC 接收链路需要分别确认。

当前厂商内核在运行时解绑风扇驱动后出现过 thermal notifier NULL 调用异常，重启后恢复。后续仅正常启动使用温控，不再通过解绑、重绑风扇驱动测试 PWM。

## 录像与 COM

Ubuntu 镜像安装 `honghe-record` 和 GStreamer/FFmpeg。HDMI 输入完成实测后，录像保存至 `/data/recordings`，Ctrl+C 正常停止并写入 MKV 尾信息。脚本要求 `/data` 已挂载，避免把录像写满 eMMC；设备节点或音频卡可通过 `VIDEO`、`AUDIO_DEVICE` 指定。已实录 11.78 秒、354 帧 H.264 1080p30，并检查截帧画面。当前使用 CPU x264 编码，硬件编码插件未安装；长期录制及音画同步误差仍需进一步验证。

DB9 可用于串口设备通信，例如扫码枪、电子秤、PLC 或仪表；Modbus RTU 场景需匹配设备协议和物理电气接口。使用前确认 DB9 针脚及 RS232/RS485 电气类型，OPS 的 TTL 与 DB9 不能直接等同。

烧录与恢复参考 `FLASH_GUIDE.md`，硬件原始资料参考 `HONGHE_RK3588_DEVICE_PROBE_AND_BACKUP_REPORT.md`，版本进展参考 `IP105_BUILD_REPORT.md`。历史 README 已保存到 `old/README_before_20261011.md`。

2026-10-11 的 Ubuntu v13_hdmi 修正了供体 SD 控制器占用 LT6911 电源/插入检测引脚、复位 GPIO 极性和 HDMI 供电使能；构建和离线校验已通过。维护中的录像脚本从 LT6911 子设备查询时序，配置 CIF 格式；当前要求实际输入信号不超过 1920×1080，4K 双 MIPI 合并通路未验收。

录像：在主机运行 `honghe-record`，文件自动保存至 `/data/recordings`；`honghe-record status` 查看时序和音频状态。源电脑必须输出实际 1920×1080/60Hz；Windows 桌面分辨率与有源信号分辨率可能不同。

下载前检查磁盘空间。可用 `.\Build.ps1 -Version v14_capture -FetchOnly -OutputDir D:\logcode\honghe_rk3588\output` 指定其他磁盘；完整压缩下载在解压失败后保留，重试复用并核对原始镜像 SHA-256。历史 v13 镜像因 E 盘空间不足迁移至 `D:\logcode\honghe_rk3588\image_archive\`，哈希已复核一致。

带 HDMI 音频录像：`AUDIO=1 AUDIO_DEVICE=hw:lt6911hdmiin,0 honghe-record`。默认 48kHz/S16LE/双声道，采样率可用 AUDIO_RATE 指定。源电脑需选择 Hitevision/NVIDIA HDMI 音频输出；当前驱动的 audio_present 与 audio_sampling_rate 读回为0，但实际 ALSA 采样与录像中的 AAC 已验证有信号，不能凭该控制字段判断静音。

## DHCP（v16 起）

双前置网口继续使用 active-backup bond0，地址、网关、DNS 由 DHCP 获取。当前实机租约为 `192.168.1.7`，租约可能变化；HDMI tty1 与调试串口在地址改变时显示 `HongHe IP (DHCP): 地址/掩码`，登录页和登录信息也显示地址。未插网线或 DHCP 尚未响应时分别显示无链路/等待租约，每5秒检查一次，不重新激活网络。

Ubuntu 与 FnNAS 均安装此服务。FnNAS 基于6.18.18-trim，其原生热控使用五个风扇档位，最高档修正为255全占空比；网络、根文件系统、内核及模块可离线核对，仍需实际烧录确认实机启动。Ubuntu 的 HDMI 采集适配不能直接用于 FnNAS 的不同内核。


## FnNAS v17 启动排查

实机 FnNAS v16 日志停在早期电源域初始化，尚未确认 NAS 启动成功。核对原厂接线发现供体 CPU 调压器错误位于 I2C0，v17 已移到原厂 I2C6，保留 CPU supply phandle；禁用供体 I2C6 RTC/Type-C 子设备。v17_i2c6_debug 使用详细 initcall 日志和 keep_bootcon，以继续定位启动问题，尚待上板验证。

```powershell
.\Build.ps1 -Distro fnnas -Version my_fnnas_debug -Config configs/fnnas-debug.json
```

历史 v16 与 v18 镜像保存在 output/ip105；当前配置分别为 configs/ubuntu/stable.json 和 configs/fnnas/build.json。以下是历史排查记录，最新结论见 v27。

补充实机日志确认 v16 已进入 initramfs，并报 CPU 调压器 I2C0 读取超时，以及 UART9/GMAC0 的 GPIO2_C2 冲突。最新 v18 包含 I2C6 修正和禁用供体 UART9（febc0000），并保留详细日志；请使用 v18 继续验证。


FnNAS v19_console_debug：v18日志在UART2正式控制台初始化附近停止，且早期输出出现重复；当前局域网未发现设备联网。v19保持v18设备树不变，仅移除详细启动参数中的keep_bootcon，其他详细日志保留，用于对比串口接管行为。是否能完成启动尚待实测；configs/fnnas-debug.json已同步去掉该参数。


FnNAS v20_early_console 是故障隔离镜像：用户确认 v19 仍停在不完整串口字符，串口1500000/8N1/流控设置正常、HDMI无画面，局域网未发现设备。通过 configs/fnnas-early-console.json 暂时禁用正式 UART2 驱动，仅保留轮询 earlycon，并使用 keep_bootcon/clk_ignore_unused 保持早期日志；用于排查正式 UART 接管/时钟路径。该模式没有 ttyS2 串口登录，HDMI输出和NAS启动仍待验证；普通构建默认不启用隔离模式。


## FnNAS v21 / v22（当前排查版本）

用户确认此前串口线松动，旧记录中的“串口停止”不能作为内核卡死证据。最新完整日志已进入/init，I2C6两颗CPU调压器探测成功，SATA识别ST1000LM048并协商6Gbps；GMAC明确因SFC占用GPIO2-8失败。v21_pinmux按原厂禁用SFC和I2S2，恢复正常UART2；适配器增加启用设备的GMAC引脚重叠检查。普通一键构建纳入修正。

v22_headless包含相同引脚修正，专用configs/fnnas-headless.json临时禁用显示子系统、VOP和两个HDMI输出控制器；仅用于区分HDMI绑定与后续启动是否相关，无HDMI画面是预期行为，串口/网络用于观察。默认构建仍启用显示。两版尚待实机启动验证，不能仅凭驱动probe成功宣称HDMI输出或NAS正常。
# FnNAS PCIe3 启动隔离诊断（v23）

v22 最新串口日志停在 `/pcie@fe150000` 的地址窗口输出，PCIe3 PHY 驱动已经初始化成功，但没有网卡枚举或真实根切换的证据。最后一条日志不等于已定位故障。

使用 `configs/fnnas-pcie-isolation.json` 可以复现 v23：

```powershell
.\Build.ps1 -Distro fnnas -Version v23_pcie_isolation -Config configs/fnnas-pcie-isolation.json
```

该配置在 headless 基础上仅额外关闭 `/pcie@fe150000` 和 `/pcie@fe160000`，两个前置 RTL8111H 网口不可用，HDMI 输出也关闭。保留 PCIe3 PHY、OPS GMAC、SATA、USB 和正常 UART2，先通过串口观察是否进入真实根和登录。`fnnas_disable_pcie3` 默认为 false；普通构建继续启用两路网口。诊断版不是最终可用镜像。



## FnNAS v24：GMAC 隔离

v23 实机确认两路 PCIe3 控制器没有 probe，但仍停在 initramfs 的 GMAC 硬件能力初始化阶段，末尾为 L3L4 Flow TC。不能把原因仅归于 PCIe3 控制器。v24 相比 v23 仅额外禁用 OPS GMAC `/ethernet@fe1b0000`，仍保留 PHY、SATA、USB 和 UART2；诊断版没有前置网口、OPS GMAC 或 HDMI 输出，需串口验证。构建：`.\Build.ps1 -Distro fnnas -Version v24_network_isolation -Config configs/fnnas-network-isolation.json`。普通构建的 `fnnas_disable_gmac` 默认为 false。


## FnNAS v25：udev 之前的串口诊断 shell

v24 关闭前置 PCIe3、OPS GMAC 和 HDMI/VOP 后，仍在 initramfs 的 udev 驱动加载阶段停止。末尾为 USB/DP PHY probe 返回0，不能据此认定 USB/DP PHY 是根因。

已提取实际配套 initramfs，确认 `/init` 在 `run_scripts /scripts/init-top`（udev 触发自动加载）之前执行 `maybe_break top`，其 `panic()` 在设置任何 `panic=` 参数时禁止 shell。因此 v25 保持 v24 硬件状态，仅设置 `break=top`、使用单一 `console=ttyS2,1500000` 并移除 `panic=10`，预期停在 `(initramfs)` 提示符；不是 NAS 正常启动。

构建：`.\Build.ps1 -Distro fnnas -Version v25_rescue_shell -Config configs/fnnas-rescue-shell.json`。`fnnas_rescue_shell` 默认为 false，普通构建保持原有自动启动和 panic 参数。先在提示符执行 `echo SHELL_OK; cat /proc/uptime; cat /proc/modules; ps`，保留串口日志，暂不执行 `exit`，后续逐个加载驱动来收集停点。


## FnNAS v26：无需输入的自动诊断

v25 可以进入 initramfs shell，99秒仍有内核日志，但用户无法输入。故不能将停止打印直接等同整机死机，也尚不能确定 UART RX 或具体阻塞驱动。

`configs/fnnas-automatic-diagnostics.json` 在 v25 硬件状态上重打包匹配的 initramfs，在 udev 之前运行 `honghe-autodiag.sh`。保留716个模块且逐文件哈希与原 initramfs 相同，自动只读挂载 Btrfs 根分区、打印串口计数，每10秒输出 HEARTBEAT，再依次加载 PHY/connector 模块并运行 udev。单阶段30秒仍未完成时打印任务和阻塞栈，保持定时标记；不卸载驱动、不执行磁盘写入、不进入正常 NAS 登录。脚本原始日志在本次 initramfs 的 `/run/honghe-autodiag/`，断电后消失，需保留串口输出。

构建：`.\Build.ps1 -Distro fnnas -Version v26_auto_probe -Config configs/fnnas-automatic-diagnostics.json`。刷入后等待至少3分钟，期间按几次回车用于比较 ttyS2 RX 计数，不需要输入命令。标记为 `[HONGHE-AUTODIAG]`。普通构建的 `fnnas_auto_diag` 默认为 false。

已交付且通过验证的文件为 `fnnas_honghe_rk3588_dhcp_v26_auto_probe.img`；服务器上的 v26_automatic_diagnostics / v26_autodiag 是打包格式验证失败的构建，未作为镜像交付，不能用于烧录。

## FnNAS v27：根挂载错误取证

v26 心跳持续到 84 秒，87 秒仍有内核输出。Btrfs 根挂载返回 Invalid argument 后脚本主动等待，后续模块和 udev 未执行，不能据此归因于某个 PHY 或磁盘损坏。ttyS2 RX 为 0，输入路径仍待核对。

v27 增加分区、文件系统、blkid 和挂载失败后的内核日志。仅在块设备只读保护确认后重试不带 nologreplay 的挂载；挂载立即失败时继续独立驱动诊断，超时则保留现场和心跳。磁盘不格式化，未挂载成功也不会尝试进入真实根。

```powershell
.\Build-FnNAS.ps1 -Version v27_mount_diagnostics -Config configs/fnnas/automatic-diagnostics.json
```

镜像在 output/fnnas，诊断模式无 HDMI 登录和网络服务。烧录后等待三分钟，保留完整串口输出。

## FnNAS v28：DWC3 控制器对比

v27 证实初次挂载失败来自飞牛内核不接受 nologreplay 选项；块设备只读保护后去掉该选项，根分区可读取 Debian 12 系统文件，并卸载成功。随后加载 phy_rockchip_usbdp 时日志停止，未见模块 END、心跳或超时标记；PHY probe 返回成功不等于整个模块加载完成。

v28 使用 configs/fnnas/dwc3-isolation.json，在 v27 基础上仅禁用 /usb@fc000000 和 /usb@fc400000 两个 DWC3 控制器，保留 USB/DP PHY 的加载测试和独立 USB2 EHCI/OHCI 控制器。这是诊断对比，不宣称已定位根因。Ubuntu 冻结源码哈希再次核对无变动。

镜像：output/fnnas/fnnas_honghe_rk3588_dhcp_v28_dwc3_isolation.img。烧录后等待三分钟，保留完整串口日志，尤其是 module-phy_rockchip_usbdp 的 END 或 WAITING，以及后续心跳。

## FnNAS v29：USB/DP PHY 探测隔离

v28 关闭 DWC3 后仍在加载 phy_rockchip_usbdp 时停止输出，末尾为 fed80000 PHY probe 返回0；没有模块 END 或后续心跳。couldn't find this PHY's USB3 controller 来自诊断版关闭 DWC3 的配置，不代表发现新的硬件损坏。

v29 保留 v28 其他设置，额外禁用 /phy@fed80000 和 /phy@fed90000，仍执行同一个 modprobe 测试，用于比较没有启用 PHY 节点时模块加载能否完成。配置为 configs/fnnas/usbdp-phy-isolation.json，普通构建不启用该选项。禁止为测试热解绑或卸载风扇等驱动。

镜像：output/fnnas/fnnas_honghe_rk3588_dhcp_v29_usbdp_phy_isolation.img。通过受 SHA-256 保护的差分传输在本地重建完整镜像，原 v28 文件保留不变。诊断版暂不启用网络、HDMI 和 USB3 功能；独立 USB2 控制器保留，实际功能未进一步验证。

- [FnNAS ES8336模拟音频修复与听音验证](docs/FnNAS-0701-analog-audio.md)

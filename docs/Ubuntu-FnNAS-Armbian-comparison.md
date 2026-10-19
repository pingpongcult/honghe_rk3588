# 鸿合 E088：Ubuntu、FnNAS 与 Armbian 适配对比

核对日期：2026-10-11。Ubuntu 基准为已实机验证的 v16_dhcp；FnNAS 参数取 v28 配套内核配置和 DTB，v29 是探测隔离镜像，尚未收到其上板结果。本文区分已测结果与移植推断。

## 为什么 Ubuntu 可启动，飞牛仍需适配

两者均运行 ARM64 Linux 并支持 RK3588，但当前工程没有两份内核的完整源码提交记录，不能证明它们来自相同提交和补丁集。实际内核版本、配置和设备树绑定已经不同。Ubuntu 的实测结果证明板级硬件及该内核组合可以工作，不自动证明飞牛内核能够解释相同 DTB。

| 项目 | Ubuntu 稳定 v16 | FnNAS |
| --- | --- | --- |
| 用户空间 | Ubuntu 22.04 Jammy | Debian 12 Bookworm 基础上的飞牛服务 |
| 内核 | 6.1.99-rockchip-rk3588 | 6.18.18-trim #491 |
| 根文件系统 | ext4 | Btrfs |
| USB/DP PHY | CONFIG_PHY_ROCKCHIP_USBDP=y，编入内核 | =m，由 initramfs/udev 加载 |
| 前置 RTL8111H 驱动 | r8168 模块 | r8169 模块 |
| OPS GMAC 驱动 | CONFIG_DWMAC_ROCKCHIP=y | =m |
| ES8316 音频驱动 | =y | =m |
| DWC3 路径 | /usbdrd3_0/usb@fc000000 | /usb@fc000000 |
| DWC3 compatible | snps,dwc3 | rockchip,rk3588-dwc3 与 snps,dwc3 |
| PCIe reset-names | pcie、periph | pwr、pipe |
| 第二路 USB/DP PHY fed90000 | 禁用 | v28 中仍启用，v29 诊断禁用 |
| 第二路 USB fc400000 的配置 | peripheral、仅 usb2-phy | host、usb2-phy + usb3-phy；v28 控制器诊断禁用 |
| 实机状态 | 启动、双网口、SATA、PWM、模拟音频、1080p HDMI 输入已验证 | 根分区只读可读取；正常 NAS 启动尚未验证 |

GPIO 接线、供电极性和 PCIe 通道来自同一块板，原则上应一致；compatible、时钟/复位编号、PHY 参数和组件图必须按目标内核绑定表达。不能把 Ubuntu 的整个 DTB 直接替换到飞牛。=y/=m 影响探测时序，但仅凭这一差异不能认定它就是故障原因。

当前迁移还存在 USB 适配缺口：Ubuntu 已按原厂关闭第二路 USB/DP PHY并修正 USB 模式，飞牛保留了基础板的部分配置。诊断版暂时禁用的网络、HDMI 和 USB 节点不代表最终配置。

## 最新启动证据

- v26 根挂载 Invalid argument：v27 日志证实飞牛内核拒绝 nologreplay。它是诊断脚本的参数不兼容，不是已证明的镜像损坏，也不是原正常启动参数。
- v27 用 blockdev 设置根分区只读，再不带 nologreplay 挂载，读取 /etc/os-release 和 /sbin/init 成功，卸载成功。这里不对 SATA 数据盘写入。
- v27 加载 phy_rockchip_usbdp 后停止输出；未观察到模块 END、30 秒 WAITING 或后续心跳。
- v28 禁用两个 DWC3 控制器后仍在同一模块阶段停止。couldn't find this PHY's USB3 controller 是关闭控制器产生的预期配置差异，不代表硬件损坏。
- v29 同时禁用 fed80000、fed90000 PHY 节点，保留同一 modprobe 测试，用来比较无启用 PHY 节点时模块能否完成加载。完整镜像已校验，实机结果待补充。

下一步要核对 PHY、供电、复位和时钟的驱动绑定及探测依赖，并从最小可启动配置逐项恢复硬件；当前证据还不足以指认单一驱动或宣称 DTS 已全部正确。稳定 Ubuntu 的源码、配置和输出已独立冻结，飞牛实验不改动它。

## Armbian 是否更容易移植

判断：优先考虑 Armbian 的 RK3588 vendor 6.1 分支，它可能比当前飞牛 6.18 定制内核更接近本机已验证组合。这个判断来自内核路线相近及已有 BSP 构建支持，尚不是实机验证结果。

Armbian 官方 Orange Pi 5 Plus 配置支持 current、edge、vendor 三条路线，板族为 rockchip-rk3588。当前 vendor 家族配置指定 Linux 6.1、armbian/linux-rockchip 的 rk-6.1-rkr7.2 分支。这与稳定 Ubuntu 的 6.1.99 主次版本接近，但提交、补丁和配置仍可能不同，不能直接保证 DTB 或内核模块兼容。[官方板配置](https://github.com/armbian/build/blob/main/config/boards/orangepi5-plus.conf)、[官方 RK3588 家族配置](https://github.com/armbian/build/blob/main/config/sources/families/rockchip-rk3588.conf)

官方添加板卡指南说明，已支持的 SoC 家族通常可以从新增板配置入手；仍需该板的启动、设备树、驱动和验证资料。[添加板卡指南](https://docs.armbian.com/build-framework/adding-a-board/)

建议路线：

1. 在独立 builds/armbian、configs/armbian、output/armbian 和服务器项目目录中试验，保留 Ubuntu 冻结基线。
2. 先复用已验证的原厂 Loader/U-Boot/Trust 引导方案；检查 Armbian 分区与启动脚本，避免写入 Orange Pi 专用引导配置。
3. 以 vendor 6.1 配套 DTS 为底稿，将鸿合供电、PCIe、SATA、PWM、串口、USB 的板级信息按其绑定迁移，不能直接照搬 Orange Pi 5 Plus DTB。
4. 先验证串口登录、eMMC 根挂载、网络和 SATA，再验证 PWM 与音频，最后恢复 LT6911UXC HDMI 输入及 MIPI/CIF 图。
5. HDMI 录屏需要核对该分支是否含 LT6911UXC 驱动、对应内核配置、MIPI/CIF 和编码接口；Armbian 支持 Orange Pi 的 HDMI 不等于支持鸿合的独立接收芯片。
6. 固定经过验证的源码提交、构建配置和模块集合。若先用 Armbian 用户空间搭配现有 Ubuntu 内核做验证，应明确标为定制组合，管理内核升级，不能称为官方受支持镜像。

用户授权清理后，根分区释放约53GiB、数据盘释放约13GiB，并在独立 `project/armbian-experimental` 拉取官方构建框架，启动 vendor 6.1 / Debian 12 Bookworm 构建。框架提交固定为 `9d855fe8ebf16a81f07e3b5ced62b090dd541c4a`，首次构建解析到内核6.1.172；稳定 Ubuntu 源码哈希仍全部匹配。构建步骤、离线检查与首次登录见 [Armbian 独立构建说明](Armbian-build.md)。实机验收仍需烧录后完成。

首个 Armbian `a02_vendor` 完整镜像已构建并下载，raw SHA-256一致，GPT、ext4、原厂引导区及关键驱动配置检查通过；尚未实机验证。CPU调压器已按原厂接线迁移至I²C6，说明即使同为 vendor 6.1，供体 DTS 也仍需逐项核对，不能视为与稳定 Ubuntu 完全相同。

## 本地证据

- dts/dts-ubuntu-6.1.99-v16_dhcp：稳定 Ubuntu DTB、DTS 和内核配置。
- dts/fnnas/dts-fnnas-6.18-v28_dwc3_isolation：飞牛对比样本。
- log/validation/ubuntu-fnnas-kernel-comparison.json：核对的配置值。
- log/validation/fnnas-v27-observations.json、fnnas-v28-observations.json、fnnas-v29-isolation-check.json：诊断证据和镜像校验。

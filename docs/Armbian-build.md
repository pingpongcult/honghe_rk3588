# 鸿合 Armbian 独立实验构建

本目标是鸿合 E088 的定制实验镜像，并非 Armbian 官方已验证板卡。它与稳定 Ubuntu、FnNAS 的源码和工作目录分离，不修改它们的构建资产。

详细方法与实现原理见 [Ubuntu / Armbian 构建原理](Ubuntu-Armbian-build-methods-and-principles.md)，涵盖源码编译、APT源、启动链、DTB迁移和版本校验。

## 构建入口

```powershell
python -m pip install -r requirements.txt
.\Build-Armbian.ps1 -Version my_armbian_01
```

密码交互输入，或仅在当前进程中提供 `HONGHE_SSH_PASSWORD`。构建运行在 192.168.1.109，成果下载到 `output/armbian`；可用 `-OutputDir` 指定其他磁盘。各次使用新版本名，避免覆盖交付镜像。

- `-NoDownload`：完成服务器构建和离线检查，只下载清单。
- `-FetchOnly`：下载相同版本的已构建完整镜像，按清单验证 SHA-256。
- `-ReuseUpstreamImage`：跳过官方框架编译阶段，适配该独立目录内最近的鸿合基础镜像；用于仅修改板级适配。不是复用稳定 Ubuntu 镜像。

## 独立路径与版本

| 内容 | 路径 / 值 |
| --- | --- |
| 本地资产 | builds/armbian/src |
| 配置 | configs/armbian/build.json |
| 镜像、清单、日志 | output/armbian |
| DTS、DTB、最终内核配置 | dts/armbian |
| 服务器项目 | /data/disk_sea/logcode/honghe_rk3588/project/armbian-experimental |
| 服务器成果 | /data/disk_sea/logcode/honghe_rk3588/output/armbian |
| 官方框架 | https://github.com/armbian/build.git |
| 固定框架提交 | 9d855fe8ebf16a81f07e3b5ced62b090dd541c4a |
| 板族 / 分支 | rockchip-rk3588 / vendor |
| 用户空间 | Debian 12 Bookworm，命令行版 |
| 内核来源 | armbian/linux-rockchip，rk-6.1-rkr7.2 |

框架提交与内核源码提交已固定。首次构建从分支解析到内核源码提交 `453efc7fb4ab346541693620d21e3cc4b73b8d3c`、6.1.172，已写入独立配置；后续构建显式使用该提交。每个成果保存内核版本和基础镜像哈希，实机通过后再确定正式基线。

## 适配与检查

官方 Orange Pi 5 Plus 配置只提供板族编译起点。最终使用该次编译配套的 DTB，再迁移鸿合的板级 GPIO、供电和拓扑，不跨内核复制时钟/复位编号。内核配置从已验证 Ubuntu 配置的独立副本出发，由新内核重新归一化。

本次核对发现供体两路 CPU 调压器仍位于 I²C0，而原厂位于 I²C6；Armbian 适配副本迁移节点并保留 CPU 电源 phandle，恢复原厂 I²C6 引脚。禁用供体 RTC、Type-C 控制器和冲突 I²S2。首次编译还遇到非本机使用的 Innolux AFJ101 MIPI 面板驱动接口不兼容，已仅在 Armbian 配置中关闭该驱动，不修改稳定 Ubuntu 配置。

基础镜像使用 GPT，首分区偏移32MiB，以给原厂 Loader、U-Boot、Trust 保留空间。后处理仅写新生成的镜像文件，保留基础镜像并逐字节核对原厂引导区。随后检查分区表、ext4、根 UUID、启动脚本、配套内核/模块和设备树，下载解压后复核完整 raw 镜像 SHA-256。

新副本上的 ext4 关闭64bit、metadata_csum等旧 U-Boot 读取兼容性相关特性，然后检查文件系统。烧录完整适配镜像时使用工程 `FLASH_GUIDE.md` 的流程；本目标的官方编译起点仍继承 Orange Pi 引导包，不能用该供体包覆盖已恢复的原厂引导区。

双前置 RTL 网口使用 active-backup bond0 和 DHCP；屏幕/串口显示获取的 IP。SATA 通过已测硬盘 UUID 自动挂载 `/data`，不格式化数据盘。包含模拟音频初始化、PWM 板级配置与 `honghe-record`，录像依赖单独安装。内核、DTB、引导包设置 hold，更新这些包前需重新执行板级适配。

离线检查不能证明设备能够启动或各接口可用。首次烧录后依次验证串口、HDMI 输出、网络、SATA、风扇、模拟音频、HDMI 输入；PoE 电源和 DB9 电气接口仍需实测。禁止通过运行时解绑风扇驱动验证 PWM，避免已出现过的热控通知链异常。

## 首次登录

保留 Armbian 的首次登录流程。官方说明 SSH 初始账户为 `root`，密码 `1234`，登录后要求修改密码并创建普通用户；IP 从 DHCP 获取。[官方首次登录说明](https://docs.armbian.com/getting-started/first-boot-and-login/)

本镜像不是 FnNAS，不包含飞牛 NAS 应用；也不自动继承 Ubuntu 上的 ThreatEye 应用。串口为1500000、8N1、关闭流控。

## 首个交付镜像（2026-10-11）

- 文件：`output/armbian/armbian_honghe_rk3588_bookworm_vendor_a02_vendor.img`。
- 大小：4,311,744,512 字节，约4.016GiB。首次基础镜像被框架设为16MiB起始，后处理在新副本中整体迁移到32MiB并增加16MiB文件空间，保持原分区完整大小；后续配置已验证直接使用32MiB。
- 内核：`6.1.172-vendor-rk35xx`；RTL8168 与 bonding 为模块，ES8316、LT6911UXC 已启用，PWM 风扇模块已生成。
- 完整 raw SHA-256：`7f3ce40568620ea2efabba2c4ec6e8d6a19ff0d4f94d3e426c14e6269766e03a`。
- 服务器生成及本地解压后 SHA-256 一致；主、备 GPT 的头部和分区数组 CRC 均通过，两份数组一致。原厂引导区回读一致，ext4离线检查通过。
- 成品包含 FFmpeg、V4L2、GStreamer、ALSA；DHCP、IP显示及 `/data` UUID 挂载配置已安装。三个内核/DTB/引导包已设置 hold。
- DTS、DTB、内核配置和文件系统检查保存在 `dts/armbian/dts-armbian-a02_vendor`；清单位于 `output/armbian/build-a02_vendor.json`，GPT检查位于 `log/validation/armbian-a02-gpt-check.json`。
- 框架未来构建配置已用 `config-dump-json` 验证：内核来源是固定 commit，OFFSET=32。稳定 Ubuntu 的锁定文件哈希再次全部通过。

**实机尚未验证。** 当前成果是可供烧录测试的实验镜像，离线检查不能保证启动、网口、SATA、音频、PWM或HDMI输入已在该内核通过验收。

## 国内 APT 源版本 a04_cn（2026-10-11）

本版复用本流水线已编译的基础镜像，只重新生成鸿合适配成品；内核保持6.1.172。APT采用中国科大HTTPS源：`/debian`、`/debian-security`、`/armbian`，发行版仍是Bookworm，原有Signed-By和组件保留。

镜像文件：`armbian_honghe_rk3588_bookworm_vendor_a04_cn.img`；完整SHA-256为 `8a2ac17c3bc5bfcde0e20c9433cb46111dee632b60af89ce3674825d5dc66b7c`，大小4,311,744,512字节。

服务器仍保存在 `/data/disk_sea/logcode/honghe_rk3588/output/armbian`。E盘空间不足，本版本地下载目录为 `C:\Users\ADMIN\Documents\honghe_rk3588\output\armbian`；旧a02保留原位置。

APT真实更新及默认签名验证通过；根文件系统、原厂引导区和GPT离线检查通过。证据保存在 `dts/armbian/dts-armbian-a04_cn/apt-update.txt`、`apt-mirrors.json` 和文件系统报告。独立 GitHub configng 仓库没有经验证的国内镜像，已备份到 `/etc/honghe/original-apt` 并停用，已安装armbian-config保留。

完整镜像已下载并解压，本地SHA-256与服务器清单一致，主备GPT再次核对通过。清单、校验文件和本地GPT报告也复制到工程 `output/armbian`，其中 `local-artifact-a04_cn.json` 记录完整镜像在C盘的位置。

后续 Build-Armbian 默认在最终适配阶段安装国内源并验证。官方框架构建阶段的APT下载、Git源码拉取及109主机源没有在本次换源中修改。Ubuntu稳定资产保持锁定。a04仍待实机验证。

## 应用预装版本 a07_apps（2026-10-12）

后续构建另包含 [周期风扇策略](Armbian-periodic-fan.md)：低温每5分钟通风20秒，升温持续散热。已交付a07文件没有改写；现机通过在线安装生效。

镜像扩展为8GiB，预装Docker、Compose V2、CasaOS、1Panel、AList、ifconfig、chrony/ntpdate及文件系统和网络工具。Docker数据位于SATA `/data/docker`，CasaOS数据 `/data/casaos`，并加入bond识别修正。新面板密码首次启动按设备生成，系统用户仍采用Armbian首次登录流程。

完整软件版本、Docker实机拉取结果、NTFS挂载方法、独立WAN/LAN与bond的关系，见 [预装应用、Docker和存储说明](Armbian-default-apps-Docker-and-storage.md)。本版经过离线检查和隔离的AList/1Panel初始化及HTTP检查，仍需要烧录验证整机启动。

# 鸿合 E088：Ubuntu 与 Armbian 构建方法及原理

更新：2026-10-11。本文对应工程当前脚本，区分“源码编译”“镜像适配”和“APT 软件源”。Ubuntu 已验证的硬件结果不能直接作为 Armbian 的验收结果。

## 1. 两条流水线实际做了什么

| 项目 | Ubuntu 稳定版 | Armbian 实验版 |
| --- | --- | --- |
| 用户空间 | Ubuntu 22.04 Jammy | Debian 12 Bookworm |
| 内核 | 基础镜像配套 6.1.99-rockchip-rk3588 | 本工程从固定源码提交编译 6.1.172-vendor-rk35xx |
| 输入 | 已有 Orange Pi 5 Plus Ubuntu 镜像 | Armbian 官方构建框架、Linux 源码、板卡配置 |
| 主要动作 | 复制基础镜像，适配 DTB、引导、网络、音视频服务 | 编译内核/模块/DTB、组装 Debian 根文件系统，再做鸿合适配 |
| 引导区 | 恢复鸿合原厂 Loader、U-Boot、Trust | 同样恢复鸿合原厂引导区 |
| 状态 | v16_dhcp 稳定资产冻结，已有接口实测 | 完成编译及离线校验，仍待上板验收 |

**当前 Build-Ubuntu.ps1 不从头编译 Linux 或 Ubuntu 用户空间。** 它是可重复执行的镜像适配入口；Ubuntu 基础内核的确切源码提交、补丁集和工具链尚未由该入口锁定。把保存的 DTS 用 dtc 编译成 DTB，也不等于从源码重建整个内核。

Armbian 完整入口会编译内核；但 Debian 的 libc、systemd、FFmpeg 等用户空间程序来自 APT 预编译包，并未逐个从源码编译。`-ReuseUpstreamImage` 则只复用本流水线已生成的基础镜像，跳过内核编译。

## 2. 目录与输入保护

Windows 工程：`E:\logcode\honghe_rk3588`。构建主机：`yan@192.168.1.109`。服务器工程根：`/data/disk_sea/logcode/honghe_rk3588`。

| 内容 | Ubuntu | Armbian |
| --- | --- | --- |
| 入口 | Build-Ubuntu.ps1 | Build-Armbian.ps1 |
| 维护源码 | builds/ubuntu/src | builds/armbian/src |
| 参数 | configs/ubuntu/stable.json | configs/armbian/build.json |
| 独立服务器工作区 | project/ubuntu-stable | project/armbian-experimental |
| 版本资产快照 | runs/版本/assets | runs/版本/assets |
| 服务器成品 | output/ubuntu | output/armbian |
| 本地默认下载 | output/ubuntu | output/armbian |
| 板级证据 | dts/ubuntu | dts/armbian |

原厂备份 `backup/gpt_loader_16M.img`、`backup/uboot.img`、`backup/trust.img` 和 `dts/fdt.dtb` 只作为输入。脚本操作新复制的 `.img` 文件及其 loop 分区，不写物理 eMMC，不格式化 SATA。

Ubuntu 入口先验证 `builds/ubuntu/src/stable-lock.json` 的源码 SHA-256，变化就拒绝构建。三条流水线还有 pipeline 标识检查，防止误用另一系统的配置。修改 Armbian 的 APT 或 DTS 不会修改 Ubuntu 的锁定文件。

## 3. 在 Windows 一键构建

### 3.1 环境与空间

安装 Python 3.11 或更高版本，并安装工程依赖：

```powershell
Set-Location E:\logcode\honghe_rk3588
python -m pip install -r requirements.txt
```

入口使用 Paramiko 连接服务器，需要 SSH、sudo 和外网下载可用；密码交互输入，或只在当前进程通过 `HONGHE_SSH_PASSWORD` 提供。不要把密码写入 JSON、脚本或文档。

服务器需要 Linux 镜像工具，例如 losetup、sgdisk、e2fsprogs、dtc、fdtget/fdtput、mkimage；跨架构 chroot 还需要已配置的 ARM64 binfmt/QEMU。官方 Armbian 编译阶段需要编译依赖和更大缓存空间，109 已具备本次成功构建的环境。

下载时同时容纳压缩传输文件和完整 raw 镜像。a04 的完整镜像约4GB，预留至少6GB本地空间；Ubuntu 输入及成品更大，应按实际清单大小预留。服务器已有内核源码/包缓存，后续增量构建的空间需求不等于首次完整构建。

### 3.2 Ubuntu 稳定镜像

```powershell
.\Build-Ubuntu.ps1 -Version ubuntu_stable_20261011 -OutputDir C:\Users\ADMIN\Documents\honghe_rk3588\output\ubuntu
```

版本名必须唯一。构建结束后自动下载清单、校验文件、DTS/DTB，以及压缩传输后解压的完整镜像。

只在服务器生成镜像：

```powershell
.\Build-Ubuntu.ps1 -Version ubuntu_stable_20261011 -NoDownload
```

下载该入口生成的已有版本：

```powershell
.\Build-Ubuntu.ps1 -Version ubuntu_stable_20261011 -FetchOnly -OutputDir C:\Users\ADMIN\Documents\honghe_rk3588\output\ubuntu
```

`-FetchOnly` 查询独立 Ubuntu 输出目录，不能用它直接下载历史 `output/ip105` 文件。稳定配置中的 `ubuntu_base` 指向 `Orangepi5plus_1.2.2_ubuntu_jammy_server_linux6.1.99.img`；基础镜像必须存在。配置中历史 `fnnas_base` 字段不代表本入口会构建飞牛，入口实际只接受 Ubuntu。

### 3.3 Armbian 完整编译

```powershell
.\Build-Armbian.ps1 -Version armbian_full_20261011 -OutputDir C:\Users\ADMIN\Documents\honghe_rk3588\output\armbian
```

入口拉取 `https://github.com/armbian/build.git`，检出固定框架提交，将本工程 board、extension、内核配置、customize-image 上传到独立 userpatches，然后运行官方 compile.sh。

当前关键参数：

```text
BOARD=honghe-e088
BRANCH=vendor
RELEASE=bookworm
BUILD_MINIMAL=no
BUILD_DESKTOP=no
KERNEL_CONFIGURE=no
IMAGE_PARTITION_TABLE=gpt
FIXED_IMAGE_SIZE=8192
COMPRESS_OUTPUTIMAGE=sha,img
HONGHE_KERNEL_COMMIT=453efc7fb4ab346541693620d21e3cc4b73b8d3c
```

框架提交为 `9d855fe8ebf16a81f07e3b5ced62b090dd541c4a`。`honghe-e088.csc` 从 Orange Pi 5 Plus 板族配置起步；`honghe-kernel-pin.sh` 在板族配置完成后设置 `KERNELBRANCH=commit:固定提交` 与 `OFFSET=32`。这个晚期钩子很关键：板族会覆盖过早传入的内核分支及分区偏移，单独在命令行写 OFFSET=32 不足以保证生效。

日常只改 APT、服务或板级适配时：

```powershell
.\Build-Armbian.ps1 -Version armbian_adapt_20261011 -ReuseUpstreamImage -OutputDir C:\Users\ADMIN\Documents\honghe_rk3588\output\armbian
```

这会使用独立 Armbian `build/output/images` 中最近的鸿合基础镜像；清单记录其哈希。若改了内核配置、源码提交或补丁，必须省略 `-ReuseUpstreamImage`，重新执行编译。`-NoDownload`、`-FetchOnly` 的用途与 Ubuntu 相同。

## 4. 从通电到 systemd：每个文件的作用

```mermaid
flowchart TD
  A[BootROM] --> B[原厂 Loader / SPL：初始化 DDR]
  B --> C[原厂 Trust / ATF / OP-TEE 与 U-Boot]
  C --> D[boot.scr 或 extlinux.conf]
  D --> E[Image + 配套 DTB + uInitrd]
  E --> F[内核：时钟、电源域、总线和设备驱动]
  F --> G[initramfs：加载早期模块，查找根 UUID]
  G --> H[挂载 ext4 根，切换根文件系统]
  H --> I[systemd：网络、IP显示、音频和登录]
```

`Image` 是内核本体；`/lib/modules/内核版本` 是该内核的模块；DTB 描述板上设备及接线；`uInitrd` 是带 U-Boot 头部的早期根文件系统，真正的根尚未挂载时就运行。四者需要配套。initramfs 启动了 BusyBox，只证明进入早期用户空间，不能证明根切换和 NAS 服务已完成。

启动脚本将内核、DTB、initrd 放到 `0x02080000`、`0x08300000`、`0x0a200000`，传递根 UUID 和串口参数，然后 booti。脚本只在 load 成功后执行下一步，避免加载失败后继续使用无效地址。

串口调试配置为 `ttyS2,1500000`，earlycon 对应 `0xfeb50000`；登录 getty 也使用同样波特率。earlycon 输出、正式 ttyS2 驱动、getty 输入是不同阶段。日志有输出而 RX=0 不能直接说明 CPU 卡死，应结合自动心跳、RX 接线和正式串口初始化判断。

## 5. 镜像分区与原厂引导的原理

完整 `.img` 是磁盘映像，含 GPT、分区内容及分区前的原始引导区，并非一个普通压缩包。

| 内容 | 当前写入起点 | 说明 |
| --- | --- | --- |
| Loader 片段 | LBA64，即32KiB | 从原厂备份截取至 LBA16384 前，保留新 GPT |
| U-Boot | LBA16384，即8MiB | 原厂 uboot.img |
| Trust | LBA24576，即12MiB | 原厂 trust.img |
| Armbian ext4 分区 | LBA65536，即32MiB | 给原厂引导区留出安全空间 |

签名链及 DDR 初始化与具体硬件有关，所以不能直接用供体 Orange Pi 的 Loader 替代鸿合原厂引导。后处理写完会回读比对原厂片段，原始备份不变。

第一次 Armbian 基础镜像的首分区是16MiB，后处理从完整基础镜像读取，将分区整体复制到新镜像32MiB处，再重建 GPT；不在同一重叠区域边读边写。未来完整编译的晚期钩子已固定32MiB。

旧 U-Boot 的 ext4 读取能力有限，Armbian 新副本关闭64bit、metadata_csum、metadata_csum_seed、orphan_file相关特性，并运行 e2fsck。必须在未挂载的新副本上进行。主、备 GPT 的头部与分区数组 CRC、分区位置、文件系统检查，以及最终完整文件 SHA-256 共同覆盖不同层的完整性。

根分区生成新 UUID，写入 fstab、extlinux 与环境配置保持一致，避免与另一块相同基础镜像的设备冲突。SATA 的 `/data` 则使用已测数据盘 UUID，通过 nofail 挂载；缺少硬盘不会强制阻断系统启动，录像脚本仍要求 `/data` 实际挂载成功。

## 6. DTS 为什么不能跨内核直接复制

DTS 是文本描述，DTB 是 dtc 编译的二进制描述。`compatible` 选择驱动，`reg` 给出寄存器或总线地址，`clocks`、`resets`、`*-supply`、`pinctrl` 通过 phandle 引用其他节点。GPIO 还包含控制器、引脚和有效极性。

本工程从目标内核配套的 Orange Pi DTB 起步，迁移鸿合原厂的接线拓扑，保留目标内核的时钟、复位、电源域定义。不能把 vendor 6.1 的所有 phandle/编号整块粘贴到 trim 6.18：内核驱动、绑定及设备树组织可能不同。上游对稳定绑定有 ABI 规则，但不能据此假定两个厂商分支的全部私有绑定互通。[Linux DT ABI 说明](https://docs.kernel.org/devicetree/bindings/ABI.html)

本机已发现的关键差异包括：CPU 调压器在 I²C6 而非供体 I²C0；前置两路 RTL8111H 走 PCIe；SATA 占用对应 combo PHY；LT6911UXC 走 I²C4 与 MIPI；UART 和 GMAC/SD/SFC 存在引脚复用冲突。禁用没有接在本板上的供体外设，是为了释放真实设备使用的引脚和资源。

内核配置同样影响结果。即使 DTB 正确，驱动未编译、模块不在 initramfs、内核/模块版本不一致、固件缺失或供应者一直延迟探测，设备仍不能工作。`-517` 是延期探测的常见返回值，需查看后续是否重试成功；最后一条日志来自并行探测，不能仅凭它认定卡死函数。

## 7. 内核源码修改的方法与边界

Armbian 的 `linux-rk35xx-vendor.config` 是独立配置副本。首次编译关闭了本板不用且接口不兼容的 Innolux AFJ101 面板驱动；RTL8168、bonding、PWM、ES8316、LT6911UXC 的最终状态以成品 `/boot/config-版本` 为准，不能只看输入配置。

修改配置或内核提交后执行完整 Build-Armbian。需要补丁时应将补丁作为维护资产纳入上传/安装流程，记录补丁哈希，再构建；当前入口尚没有通用自定义补丁目录参数，不应假定把补丁放在任意本地目录会自动生效。避免只修改服务器 cache/sources 中的临时源码，那些更改无法可靠复现。

Ubuntu 若要从源码重建6.1.99，先找到与该基础镜像匹配的内核仓库提交、全部厂商补丁、原始配置与工具链，再创建新的实验目录。基本次序是：固定源码及补丁 → olddefconfig → 编译 Image/modules/DTB → 将同版本模块安装到新根文件系统 → depmod → 生成匹配 initramfs/uInitrd → 执行鸿合适配 → 离线及实机验收。这个方案还未接入稳定入口，不能只换 Image 或强行刷新 stable-lock 当作完成了兼容验证。

若只调板级 GPIO，优先修改适配器中的接线规则，并保留原厂DTB、目标原生DTB、生成DTS/DTB。反编译输出用于核对和追踪，并不恢复原始 include、宏和源码注释。

## 8. APT 国内源及校验原理

APT 仓库是安装/更新预编译软件包的来源，与 Git 内核源码仓库、Python pip 源、Armbian 编译缓存是不同层。修改成品 APT 不会自动改变109主机的源，也不会把 GitHub 源码下载转到国内。

Armbian a04_cn 使用以下国内 HTTPS 源，继续保持 Bookworm 发行版和原有组件：

```text
Debian：       https://mirrors.ustc.edu.cn/debian
安全更新：     https://mirrors.ustc.edu.cn/debian-security
Armbian：      https://mirrors.ustc.edu.cn/armbian
```

对应文件是 `/etc/apt/sources.list.d/debian.sources` 与 `armbian.sources`，使用 DEB822 格式；不额外添加传统 sources.list，避免重复仓库。Signed-By 仍使用 Debian/Armbian 原有 keyring，保留 HTTPS、仓库签名和有效期检查。配置保存在 `configs/armbian/build.json`，最终适配阶段由 `configure_apt_mirrors.py` 安装并执行真正的 apt-get update，签名或索引失败就不交付成功清单。

验证 chroot 时临时绑定 /dev，提供可用 DNS，退出时卸载并恢复系统原有 resolv.conf 链接。否则没有可用 /dev/null 时，apt-key 可能报“gpgv 未安装”，即使根文件系统已有验证工具；这是测试环境问题，不能通过禁用签名解决。

`https://github.armbian.com/configng` 是另一套独立仓库，未找到经核验的国内替代。本版把其源移到 `/etc/honghe/original-apt`；armbian-config 已安装的工具保留，但该独立仓库暂不参与更新。需要恢复可将备份复制回 sources.list.d，再 apt update；Debian 和普通 Armbian 源不受影响。

在主机上检查：

```bash
cat /etc/apt/sources.list.d/debian.sources
cat /etc/apt/sources.list.d/armbian.sources
sudo apt-get -o APT::Update::Error-Mode=any update
apt-cache policy
apt-mark showhold
```

内核、DTB、U-Boot 包继续 hold，防止普通升级替换定制 DTB 或原厂引导链。镜像站会同步更新，源码提交固定不等于 APT 包版本永久固定；若要字节级重现旧版本，还需固定包版本/仓库快照及工具链。每次新根UUID和包索引时间也会影响整镜像哈希。

Ubuntu ARM64 换源应使用 `ubuntu-ports` 和 Jammy，而不是 x86 的 ubuntu 仓库或 Debian Bookworm。以下仅是新实验镜像的参考，**本次没有修改稳定 Ubuntu 的 APT 或资产**：

```text
deb https://mirrors.ustc.edu.cn/ubuntu-ports jammy main restricted universe multiverse
deb https://mirrors.ustc.edu.cn/ubuntu-ports jammy-updates main restricted universe multiverse
deb https://mirrors.ustc.edu.cn/ubuntu-ports jammy-security main restricted universe multiverse
```

参考：[科大 Debian 帮助](https://mirrors.ustc.edu.cn/help/debian.html)、[科大 Armbian 仓库](https://mirrors.ustc.edu.cn/help/armbian.html)、[科大 Ubuntu Ports 帮助](https://mirrors.ustc.edu.cn/help/ubuntu-ports.html)。109本次清华 Debian请求返回403，科大三类仓库可访问，选源依据是实际访问及APT验证。

## 9. 交付与故障定位

Armbian 常用工具、CasaOS/1Panel/AList 的离线预装与首次账户生成、Docker 镜像加速、NTFS 外置盘挂载和 bond/软路由关系详见 [预装与存储说明](Armbian-default-apps-Docker-and-storage.md)。预装版本使用8192MiB镜像；新增加的配置和安装脚本只属于 Armbian 流水线。

构建结束保留完整img、build清单、SHA256SUMS、构建日志、生成的DTS/DTB、最终内核配置与离线检查报告。Armbian a04另外保存 apt-update.txt 和 apt-mirrors.json。完整文件哈希一致证明传输未损坏，不证明硬件驱动和电气接口已通过。

先看在哪一层失败：Loader/DDR → U-Boot读取分区 → 加载Image/DTB/initrd → 内核驱动 → 根UUID和文件系统 → systemd服务。只在对应层修改，避免同时替换内核、DTS、引导固件与用户空间导致无法对比。

首次上板按串口启动、HDMI输出、两路网口DHCP/切换、SATA挂载读写、PWM温控、模拟音频、HDMI1080p采集的顺序验收。不要运行时解绑风扇驱动；该厂商内核曾出现热控通知链NULL异常。记录内核版本、清单哈希、输入时序、测试命令和结果，再决定是否冻结成稳定版本。

烧录及原厂恢复见工程 `FLASH_GUIDE.md`。一键构建不会自动烧录；Armbian 本版仍是实验镜像，FnNAS 的启动问题属于独立流水线。

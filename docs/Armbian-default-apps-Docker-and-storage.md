# Armbian 预装应用、Docker、外置硬盘与软路由

本文对应独立的 `configs/armbian/build.json` 流水线。稳定 Ubuntu 和 FnNAS 的源码、配置、镜像不参与这些修改。

## 预装方法和原理

最终适配阶段把新镜像扩展为 8192MiB，扩大 GPT 根分区并执行 resize2fs。不是扩大原始基础镜像，也不写物理硬盘。APT 在离线根文件系统内安装软件；临时 policy-rc.d 禁止启动服务，恢复 DNS 和设备绑定后卸载镜像。

默认安装 net-tools（ifconfig）、iproute2、ping、DNS 查询、traceroute、mtr、tcpdump、iperf3、ethtool、curl、wget、Git、编辑器、htop、iotop、sysstat、screen、tmux、压缩工具、SMART、分区和文件系统工具、NFS/CIFS、Samba、rclone、Python、SSH、Docker。完整包列表在 build.json，实际版本记录在镜像旁的 `default-packages.tsv`。

NTP 同步使用 chrony；ntpsec-ntpdate 提供 ntpdate 命令。只启用一个校时守护进程，避免与另一个 ntpd 争用。

CasaOS、1Panel、AList 和 Docker Compose V2 从官方 ARM64 发布文件安装，URL、版本及 SHA-256 锁在 `software-lock.json`。首次下载缓存到本流水线 software-cache；每次使用前核对哈希，失败即停止。安装过程只复制文件、配置和启用 systemd 服务，面板程序不在构建服务器启动。APT 包随仓库变化，软件锁不能让整个镜像字节级重现。

| 软件 | 版本 | 默认入口 |
|---|---|---|
| CasaOS | 主服务 v0.4.15，组件版本单独锁定 | `http://主机IP:8080` |
| 1Panel | v2.3.2 | `http://主机IP:10086/随机安全入口` |
| AList | v3.64.0 | `http://主机IP:5244` |
| Docker Compose V2 | v2.39.4 | `docker compose` |

CasaOS 第一次网页访问创建其账户。1Panel 和 AList 的管理密码在目标设备首次启动时随机生成，镜像内没有共享密码或数据库。正常重启保留密码，重新烧录重新生成。登录主机后自行执行：

```bash
sudo cat /etc/honghe/panel-access.json
```

该文件仅 root 可读，包含 1Panel 用户名、密码、端口和安全入口，以及 AList 管理账户。不要将输出公开贴到日志。Armbian 本身仍保留首次登录创建系统用户的流程；重新烧录后再次要求设置是正常行为。

默认服务启动不等于所有商店应用离线预装。容器应用仍需要下载镜像，1Panel/CasaOS 商店更新也可能访问其自身网络地址。

## Docker 镜像下载

Docker 从 APT 安装，Compose V2 是独立官方 CLI 插件。新镜像的 `/etc/docker/daemon.json` 设置 `registry-mirrors`、容器日志轮转和 `data-root=/data/docker`。

候选加速地址来源于 [1Panel 官方安装脚本](https://github.com/1Panel-dev/installer/blob/v2/install.sh)。公共加速站随时可能变化，验证需要实际拉取 ARM64 镜像并运行，访问 `/v2/` 或返回 manifest 只能证明部分链路可用。构建配置允许替换 `docker_mirrors`；本次实测细节见工程 log/validation/docker-live-*.txt。

2026-10-12 在 192.168.1.9 的实际结果：Docker Hub 直连失败；docker.1panel.live 和 hub.1panel.dev 能读取清单但下载层速度低并超时；docker.1ms.run 完整拉取 Alpine ARM64 并运行成功。最终首选 docker.1ms.run、备用 docker.1panel.live，普通 `docker pull hello-world:latest` 和容器运行也成功，Homepage 原容器保持运行。备用源只作为回退，不能宣称所有仓库/镜像已测试。

```bash
sudo docker info --format '{{json .RegistryConfig.Mirrors}}'
sudo docker pull alpine:3.22
sudo docker run --rm alpine:3.22 uname -m
docker compose version
```

普通 Docker Hub 镜像（例如 `library/alpine`）由 daemon 使用加速器；`ghcr.io/...`、`quay.io/...` 等显式仓库不会自动使用 Docker Hub 加速器。它们失败时需要对应仓库的网络或 Docker daemon 代理，不能只替换软件 APT 源解决。[Docker 官方镜像缓存说明](https://docs.docker.com/docker-hub/image-library/mirror/)、[daemon 代理说明](https://docs.docker.com/engine/daemon/proxy/)

应用镜像还必须提供 linux/arm64 平台版本；只有 amd64 的应用不能靠换下载源解决。CasaOS 商店可列出应用，不等于所有条目都适配本机架构。

实机配置修改保留原 daemon.json 的其他键，不迁移已有 Docker 数据。修改后优先使用 `systemctl reload docker`；如果某选项要求重启，应先安排容器停机窗口。新镜像的 SATA 路径设置不追溯改变现有主机运行中的容器。

## SATA 与 Windows NTFS 外置盘

已有 SATA ext4 分区继续按 UUID 挂载 `/data`，保留数据；CasaOS 的 `/DATA` 链接到 `/data/casaos`，Docker 数据放 `/data/docker`，录像 `/data/recordings`。Docker 服务先检查 `/data` 是独立挂载点，磁盘缺失则不启动容器，避免写满 eMMC。镜像中记录的是当前测试 SATA 的 UUID；换另一块 SATA 盘后要按其实际 UUID 更新 fstab。

NTFS 外置盘可作为 CasaOS 文件和媒体存储使用，镜像预装 ntfs-3g、exfatprogs、udevil。插入后在存储页面检查识别和挂载；不要点击初始化或格式化。可先通过命令只读检查：

```bash
lsblk -o NAME,SIZE,FSTYPE,LABEL,UUID,MOUNTPOINTS
findmnt -t ntfs,ntfs3,fuseblk
```

没有自动挂载时，在本机确认 UUID 和设备后可手动挂载。以下的 UUID 必须替换为外置 NTFS 分区的实际值；不要沿用 SATA 的 UUID：

```bash
sudo mkdir -p /data/external
sudo mount -t ntfs-3g /dev/disk/by-uuid/实际NTFS分区UUID /data/external
findmnt /data/external
```

需要固定开机挂载可把实际 UUID 写入 `/etc/fstab`：

```text
UUID=实际NTFS分区UUID /data/external ntfs-3g defaults,nofail,x-systemd.device-timeout=10s 0 0
```

先执行 `sudo mount -a` 检查语法和挂载结果，再重启验证。容器必须显式绑定该目录才能访问。Windows 快速启动、休眠或未正常弹出可能让 NTFS 被拒绝读写或只读；优先回 Windows 检查文件系统、关闭休眠/快速启动并完整关机。不要强制删除休眠文件来绕过状态。

NTFS 适合共享文件、下载、照片和录像；Docker 的层存储、Linux 应用数据库仍使用 ext4 SATA，避免文件权限、符号链接和 overlay 文件系统兼容问题。拔盘前停止访问它的应用并卸载，固定挂载比依赖 `/dev/sdb1` 或自动分配路径更适合长期使用。此处说明不代表某块尚未接入的外置硬盘已经实测通过。

## bond 与后续软路由

当前 active-backup bond 将两个前置网口合并成 bond0，只有一份 DHCP 地址；用于 NAS 主备切换，不是两个独立网络。CasaOS 原枚举脚本排除了虚拟 bond，修正后先枚举默认路由接口，再列未被其他接口管理的物理口和 bond。IP 显示修正不会改变路由或拆分网口。

双口软路由应把 WAN 和 LAN 分开，例如下方口接上游 WAN，上方口接内部 LAN。需要停用 `honghe-poe-network.service`，取消 bond 及其成员连接自动连接，再分别创建 WAN DHCP、LAN 固定地址、LAN DHCP/DNS 服务和防火墙/NAT。只停用 service 而不处理已有 NetworkManager 连接，bond 仍可能自动恢复。

不要在线 SSH 执行未经准备的拆 bond 命令；应通过 HDMI 本机终端操作并保存原连接配置。本次保留 NAS bond，没有开启转发、DHCP 服务或软路由防火墙。前面两个口属于同一 bond 时不能分别作为独立 WAN/LAN，除非另行设计交换机 VLAN trunk 和 VLAN 子接口，复杂度更高。

开启软路由后还要审查 Docker 自动创建的转发/NAT 规则，确保 WAN 不能直接访问 CasaOS、1Panel、AList、SSH 或容器管理端口；管理入口应只在 LAN 可达。独立路由系统 VM/容器需要独立分配网卡或明确的 macvlan/VLAN 方案，普通容器 bridge 本身不会自动变成软路由。

## 一键构建

```powershell
./Build-Armbian.ps1 -Version a07_apps -ReuseUpstreamImage -OutputDir C:/Users/ADMIN/Documents/honghe_rk3588/output/armbian
```

版本号必须未使用过；有已验证的本流水线原生基础镜像时复用内核构建产物。省略 ReuseUpstreamImage 则执行固定源码的完整 Armbian 构建。源码方法详见 [构建方法与原理](Ubuntu-Armbian-build-methods-and-principles.md)。最终保留软件包版本、发布文件哈希、APT 验证、DTS/DTB、GPT、文件系统和完整镜像 SHA-256；新镜像的首次启动面板仍需实际烧录验证。

## a07_apps 交付记录

文件 `armbian_honghe_rk3588_bookworm_vendor_a07_apps.img`，大小 8,589,934,592 字节，内核仍为 6.1.172-vendor-rk35xx。服务器完整 SHA-256 为 `493c2a2b13edf1e8bb0ecfdda0b472cb9254fe00ba8e9cdac52f054c08e716ef`。

国内 APT 签名更新、各默认软件包已安装状态、发布文件哈希、软件命令、ext4、GPT 和原厂引导区回读通过。只读镜像加一次性 overlay、独立挂载/网络命名空间中测试首次账户初始化和再次运行保持密码；AList HTTP 200，1Panel core HTTP 301 正常跳转。临时账户和数据库随 overlay 删除，成品不携带共享面板密码。

该隔离测试没有运行 Docker daemon 和完整 CasaOS 服务组，也没有证明新镜像在 RK3588 上所有服务启动成功。当前实机验证的是 Docker 加速和 CasaOS bond 枚举修正；外置 NTFS 尚未接入测试。测试报告在 `dts/armbian/dts-armbian-a07_apps/panel-init-test.json`。后续一键构建自动执行隔离初始化/HTTP 检查再下载。

# 192.168.1.109 磁盘核对与清理建议

核对日期：2026-10-11。下表为清理前快照；随后按用户授权执行了已核对范围的清理，执行结果见文末。

## 两块磁盘分别接近满载

| 文件系统 | 用途 | 使用率 | 当前可用空间 |
| --- | --- | --- | --- |
| /dev/nvme1n1p2，挂载 / | 系统根分区、/home/yan、/tmp、/var | 96% | 22809026560 字节，约 21.2 GiB |
| /dev/nvme0n1，挂载 /data/disk_sea | 基础镜像、鸿合构建工程和输出 | 96% | 45364510720 字节，约 42.2 GiB |

容量数字为检查时快照，后续运行可能变化。清理 /data/disk_sea 下的镜像只能释放数据盘，不能释放系统根分区。根分区大头是 /home/yan 约369GiB；/var 约28GiB，/tmp 约7.5GiB。

## 根分区可清理候选

| 路径 / 项目 | 占用或可回收估计 | 建议与条件 |
| --- | --- | --- |
| /home/yan/.local/share/Trash | 约17GiB | 回收站；确认不需要恢复后清空，永久删除与普通移入回收站不同 |
| /home/yan/.trae-cn-server/manager-logs | 约12GiB | 8月历史日志，可按日期清理；核对未被进程打开，保留近期诊断日志 |
| /home/yan/.config/Qoder/SharedClientCache | 约14GiB | 主要是单个项目索引 index.db，关闭 Qoder 后可考虑清理；重开将重新索引，不删除 User、Backups 和项目源码 |
| /home/yan/.cache/pip | 约3.5GiB | 可重建的包下载缓存；清理后后续安装需要重新下载 |
| /var/log/journal | 约2GiB | 用 journalctl 按容量或时间裁剪，保留最近日志，不直接删除正在写入的日志文件 |
| Docker build cache | docker system df 报可回收4.607GB | 可通过 Docker 的构建缓存清理功能处理；与镜像空间可能共享，不把整个12.7GB都计入收益 |
| 四个 /tmp 旧镜像文件（下表） | 实际分配约6.32GiB | 未在 loop 列表中使用，fuser 检查未见打开进程；仍需确认不是唯一想保留的历史镜像 |

回收站、Trae旧日志、Qoder索引和pip缓存合计约46GiB，是优先核对范围；这是可清理候选，不代表已释放。不同工具的空间计量与硬链接/共享层可能影响实际收益。

四个旧临时镜像：

| 文件 | 实际分配空间 |
| --- | --- |
| /tmp/ubuntu_22.04_honghe_rk3588.img | 2.14 GiB |
| /tmp/ubuntu_honghe_rk3588.img | 2.83 GiB |
| /tmp/ubuntu_boot.img | 1.00 GiB |
| /tmp/zf9000_boot.img | 0.35 GiB |

这些镜像的时间为10月10日，不是新独立流水线的 Ubuntu v16 冻结源码或 FnNAS v29 交付镜像。尚未对旧文件逐一进行内容重复校验，因此不能宣称都是重复文件。

## 数据盘可清理候选

- /data/disk_sea/logcode/honghe_rk3588/project/runs/download-cache：约9.2GiB。
- /data/disk_sea/logcode/honghe_rk3588/project/fnnas-experimental/runs/download-cache：约3.9GiB。

上述为已生成 raw 镜像的压缩传输缓存，原始镜像仍在 output，可重新生成压缩缓存。清理之前确认没有进行下载或压缩任务，保留清单和校验值。

鸿合 output 总占用约72GiB，旧诊断镜像可考虑按版本清理，但本轮没有执行；应保留稳定 Ubuntu v16、最新飞牛诊断、所有原厂备份、基础镜像、DTS、构建配置、日志和校验清单。两次失败的 v26_automatic_diagnostics / v26_autodiag 产物不作为交付镜像，若清理应保留失败日志而删除其不合格镜像文件。

## 需要保留或单独决定的内容

- /home/yan/vmware/Ubuntu64-bit2204：约111GiB，属于虚拟机磁盘，不能按缓存删除。
- /home/yan/logcode2：约144GiB，包含 SDK、源码、工具链和共享文件；其中 orangepi-build 约22GiB，不能整体删除。
- /home/yan/anaconda3：约25GiB，其中环境约17GiB；不能把环境按缓存处理。pkgs约2.9GiB需要先用 conda 的 dry-run 核对归档缓存，不直接删除整个目录。
- Downloads 中约15GiB的安装包、旧SDK归档属于用户资料，需单独确定是否保留。两个 Anaconda 安装器大小相同，但本轮没有计算哈希，未判定为重复。
- Docker 有一个约939MB的停止容器，可回收的镜像约5.987GB；停止容器仍可能有数据，不执行容器、卷或全局 system prune。

## 当前挂载特别说明

检查时 /tmp/mnt_official_root 挂载着飞牛官方基础镜像的 Btrfs 根分区，/mnt/fnnas_test 挂载着另一个历史镜像。不能递归清空 /tmp 或这些挂载目录，那样可能进入镜像文件系统。应只按已核对的具体路径清理，挂载与 loop 的处理另行核对。

## 原始证据

log/validation/server-disk-audit-20261011.json 和 server-cleanup-candidates-20261011.json 保存容量、文件状态与 fuser 核对结果。完整目录占用和 Docker/Snap 状态也已在本次工具日志中读取。

## 已执行清理

用户明确要求删除排查到的文件后，使用 `scripts/06_remote_tools/cleanup_reviewed_server_files.py --apply` 执行定向清理。删除前重新检查进程打开文件、挂载边界和符号链接，未递归清理 `/tmp`。

- 清空回收站的 files、info、expunged，删除 pip 下载缓存和未被打开的 Qoder 索引缓存。
- 只删除超过30天的 Trae manager-logs，保留近期日志及 Qoder 用户配置、备份。
- 删除表中四个未被挂载或打开的旧临时镜像，以及两处 download-cache 的压缩传输缓存；保留原始交付镜像。
- `journalctl --vacuum-size=512M` 释放约1.6GiB；Docker 仅清理超过7天的构建缓存，释放约486MB，不删除镜像、容器或卷。

清理完成时根分区可用空间为 **79,922,851,840 字节（约74.4GiB）**，比原快照增加约53.2GiB；数据盘可用空间约55GiB，增加约13GiB。后续 Armbian 源码和构建会使用其中部分空间。

源码、虚拟机、Anaconda 环境、原厂备份、稳定 Ubuntu、最新 FnNAS 及挂载中的基础镜像均保留。执行明细见 `log/validation/server-cleanup-executed-20261011.json` 与 `server-cleanup-trash-executed-20261011.json`。

Armbian首次构建完成后的再次检查：根分区约75GiB可用（84%使用），数据盘约32GiB可用（97%使用）。新下载的源码、编译缓存、基础镜像和适配成果使用了数据盘空间，未重新占满根分区；上述清理释放量为清理时快照，不代表构建后的数据盘剩余容量。

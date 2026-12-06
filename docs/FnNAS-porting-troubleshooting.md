# 鸿合 E088 fnOS 移植问题与排查手册

记录更新至 2026-12-06。适用本工程的鸿合 HiteVision E088 RK3588、8GiB内存/16GB eMMC。面板标称两路PoE网口；本手册中的链路测试不代表已验收802.3af供电功能。其他RK3588板卡必须重新核对接线。

当前默认配置为 `configs/fnnas/build.json`，交付版本 `v13_fnos0701_audio_native_storage_r2`。这是对飞牛0701 Orange Pi 5 Plus基础镜像的板级适配；并非所有外设都已验收。构建过程见 [构建原理](FnNAS-build-principles.md)。

## 当前验收边界

| 功能 | 已有证据 | 尚未覆盖 |
| --- | --- | --- |
| eMMC启动与重启 | v13 r2 经 USB RAM 引导启动，定点修复后软重启和拔掉 OTG 的断电冷启动均恢复 DHCP 与 Web | 更换内核或引导链后的冷启动回归 |
| 前置两网口 | PCIe RTL8111H，千兆通信；主备bond切换已验收 | 802.3af供电功能与长期吞吐 |
| USB Host三口 | 同一USB3 U盘逐口5000M，16MiB只读测试 | 长时吞吐、其他设备、冷启动；本U盘热重启可回落480M |
| CPU调频 | schedutil，A55 1.8GHz/A76 2.4GHz，卸载后回落 | 长期高温压力测试 |
| Mali | OpenCL实际计算、GLES离屏渲染及读回通过 | 硬件Vulkan；当前Vulkan仍为llvmpipe |
| SATA | 6Gbps链路；早期ext4读写；用户后来初始化飞牛/vol1存储池 | 新整镜像的无盘/空盘首次启动实测 |
| 风扇 | 周期PWM响应，温控保留，服务重启计数0 | 有效测速信号 |
| ES8336兼容音频 | 48kHz立体声播放，左右耳听音确认，音量保存/恢复 | 麦克风输入、其他采样率 |
| NPU | rknpu 0.9.8绑定、3核负载接口存在，空闲时runtime suspended | RKNN模型真实推理；资源EBUSY警告未闭环 |
| HDMI | FnNAS显示曾成功创建帧缓冲 | FnNAS HDMI输入采集；Ubuntu的既有成功不能迁移当作FnNAS证据 |
| OTG/OPS/DB9 | 保留部分控制器配置 | 实体映射、双角色传输及DB9收发验收 |

## 2026-12-06：E088 冷启动停在 SPL

- 错位覆盖已经证实。40 MiB 的原厂 Android `boot.img` 曾从 LBA `0x4000` 写入。修复 Trust、保留区和整个 `BOOT` 后已逐字节回读。此后断电启动仍停在 `SPL v1.14` 的 `Ram size: f0000000`，串口未出现 MMC/FIT/主 U-Boot。原厂 SPL 对照也未到主 U-Boot。具体失效指令尚未定位。
- Linux 主机 `109` 用 `rkdeveloptool db` 临时加载 `v1.08.111` 后识别三星 eMMC 的 30,535,680 扇区。用户区全盘备份在该主机的 `/data/disk_sea/honghe-e088-emmc-backup.t2Ymhq/emmc.raw`，同目录有 `SHA256SUMS`。抽样回读包括盘头、根分区起点和盘尾。备份的 Btrfs 根分区通过只读结构检查。
- E088 的 UART2 M1 适配使用 GPIO4_D0/D1、1500000 8N1。以 U-Boot v2026.10、DDR v1.08、BL31 v1.48 构建的 RAM 版本先到主 U-Boot，随后从 eMMC 读取 `vmlinuz-6.18.18.c1145-trim` 和 `rk3588-honghe-e088.dtb`。串口进入 `trim login`，DHCP 为 `192.168.1.10`，80 跳转到 5666，5666 返回 HTTP 200，22 拒绝连接。之后为手动关机，串口记录到 `poweroff.target` 之后又进入旧 SPL 停点。
- 初次 RAM 启动前，备用 GPT 在原始 v13 r2 镜像末尾 LBA `7538687`，Linux 因实际 eMMC 更大而报告警告。飞牛启动并关机后回读，备用 GPT 已移到物理盘尾 LBA `30535679`，根分区起点不变，结束扇区与分区 GUID 发生变化。主备 GPT 校验通过，内核、DTB、`boot.scr` 和 `extlinux.conf` 哈希没变。修复前应以最新盘面生成回读清单；旧备份仍可用于对照和原区回滚。

### 定点恢复与回滚

替换文件仅覆盖 LBA `0x40–0x5fff`，大小 12,550,144 字节。原区有同尺寸回滚文件。`u-boot-rockchip.bin` 按 LBA `0x40` 放置，标准 FIT 副本在 LBA `0x4000`，包含主 U-Boot、控制 DTB 与 BL31。首版用常规 SPL 读 MMC 的方式加载 FIT，写入和回读均通过。软重启进入新 SPL 后停在 `Trying to boot from MMC1`，断电上电也未观察到主 U-Boot 或网页上线。

第二版在 IDB 的 BootROM 第二阶段镜像中包含 SPL 与 FIT，使 eMMC 路径也先从内存加载 FIT。进入主 U-Boot 后优先读取并执行 `BOOT` 上由系统维护的 `boot.scr`，适配内核更新；只有启动脚本返回时才走 v13 r2 的固定内核和 DTB 路径。升级后仍须验收新内核以及回退入口。

第二版写入后回读通过。GPT 主备表、Trust、保留区和整个 `BOOT` 与写前一致。软重启依次观察到 `Trying to boot from RAM`、FIT 各组件 SHA-256 通过、`Executing script at 0a000000`、`Starting kernel`、`trim login` 与 DHCP。19:45 拔掉 OTG、断电后重新上电，串口再次出现 SPL、`boot.scr` 和 `trim login`。19:47 从 `109` 验证 80 返回 302、5666 返回 200。`Trying to boot from RAM` 是这套 eMMC 引导中 SPL 的 FIT 读取方式，两次启动来源均为 BootROM 读取 eMMC。此构建只包含 BL31，尚未验收依赖 OP-TEE 的功能。

现场修复包在 `output/recovery/e088-v13-r2/bootrom-fit/boot-repair/`，替换文件 SHA-256 为 `9ea1f07b0fe00c57f6a1398367837806a5f816b70d23784c3fa66777cd2db4e9`。`109` 上的现场清单与回读在 `/data/disk_sea/honghe-e088-ramboot.iRHDRO/cold-repair.l3bkwV/`。另留 USB RAM 恢复文件 `output/recovery/e088-v13-r2/e088-fnnas-ram-loader.bin`。使用 [构建脚本](../scripts/05_firmware_pack/build_e088_bootrom.sh) 可在 Linux 从固定 U-Boot 提交、已校验的 rkbin DDR 与 BL31 重新构建 eMMC 产物。重建需要 ARM64 交叉工具链、U-Boot 主机依赖与 Python `pyelftools`。重建产物按自己的 SHA-256 重新验收。

生成工具为 `scripts/05_firmware_pack/prepare_e088_boot_recovery.py`，只处理普通文件。输入是同一块 eMMC 读出的 LBA `0–0xcdfff`、同一次构建的 `u-boot-rockchip.bin`、`idbloader.img` 和 `u-boot.itb`。它校验主 GPT 与分区布局、IDB/FIT 位置和字节一致性。`check … original|replacement` 同时核对修复文件与回滚文件的 SHA-256，比较 GPT、Trust、保留区和整个 `BOOT` 的摘要。

```bash
rkdeveloptool db rk3588_spl_loader_v1.08.111.bin
rkdeveloptool rfi
rkdeveloptool rl 0 843776 preflight.raw
python3 prepare_e088_boot_recovery.py prepare preflight.raw u-boot-rockchip.bin idbloader.img u-boot.itb plan
python3 prepare_e088_boot_recovery.py check preflight.raw plan original
rkdeveloptool wl 64 plan/e088-write-lba-00000040.bin
rkdeveloptool rl 0 843776 postwrite.raw
python3 prepare_e088_boot_recovery.py check postwrite.raw plan replacement
```

执行前确认主机只有一个 Rockchip 目标、型号为 E088、全盘备份已校验、Flash 容量和主 GPT 与该设备记录一致。写后必须从实际 eMMC 回读。断开 OTG 后重上电，从串口依次确认新 SPL、MMC、FIT 校验、主 U-Boot、Linux、根挂载、登录以及 DHCP/Web。关机后再次上电重复验收。冷启动失败时，重新进入 Maskrom，加载临时 Loader，把 `plan/e088-rollback-lba-00000040.bin` 写到同一 LBA `64`，再回读并用 `check … original` 验证。回滚恢复修复前盘面，USB RAM 启动包仍可用于临时启动系统。

### 防止升级后复发

- 发布前保留可用 RAM 启动包和带 SHA-256 的盘面备份。保留明确的板型、启动链版本、内核/DTB 文件、文件角色、LBA、长度与哈希。对系统更新先验证 BOOT 文件引用与板级 DTB，再验证冷启动。通过 Web 的单次临时启动不能替代冷启动验收。
- 只有验证过目标容量与布局的完整盘镜像才写 LBA `0`。在项目布局，主 U-Boot 用 4 MiB FIT `uboot.img` 写 LBA `0x4000`。Android 的 `boot.img` 只写原厂 Android GPT 标出的 boot 分区。Maskrom 临时 `db` 与永久写入 IDB 是两种操作。混用固件文件是本次已证实的损坏来源之一。
- 写入尽量只覆盖需要修复的范围。先存原区、写后回读比对、保留冷启动串口。一旦出现原本正常的 `Starting kernel` 以前的停点，先按引导层排查，暂缓在线升级及整盘重写。

## 先判断系统停在哪一层

串口参数为1500000、8N1、关闭流控。保留从上电到停止的完整文件，不只复制最后一行。追加日志可能含多次启动，应按最后一次Booting Linux/Starting kernel切分，记录实际烧录文件名与SHA256。

```text
无SPL/BL31日志 → 检查串口接线、供电、启动介质
有U-Boot但未Starting kernel → 检查镜像布局、启动脚本、文件加载
VFS/rootwait/panic → 检查根定位与内建文件系统/存储驱动
有initramfs shell → 内核已经工作；break=top可能是主动暂停
有systemd → 根分区已挂载；分析udev、服务任务与独立心跳
有DHCP/Web/SSH → 用在线证据确认具体硬件，不再只看串口末行
```

UART日志能输出，不代表RX方向正常；历史rx=0和无法打断U-Boot不能直接证明CPU卡死。项目中也曾发现串口线松动。若无法输入，先采用自动诊断/独立心跳获取只读证据，再核对接线。不要把PC的RS232、板上TTL或DB9电气接口混接。

## 问题索引：现象、证据与处理

| 现象或关键日志 | 证据与判断 | 本次处理/后续动作 |
| --- | --- | --- |
| U-Boot报No boot partition、bootrkp不存在、No ethernet found | 原厂bootloader会尝试Android/FIT/PXE等多条启动路径；不等于Linux已失败 | 以随后是否加载boot.scr/extlinux并出现Starting kernel为准；Linux前置PCIe网卡另行检查 |
| boot.scr执行乱码、SDHCI CMD17读错、source后异常 | 脚本加载失败后执行内存不能证明脚本有效；SDHCI错误也不能仅凭片段认定eMMC损坏 | 先检查读文件成功、大小/校验和与地址，再执行；禁止失败后继续source |
| fs_devread read outside partition | 曾出现旧GPT边界与读取范围不一致 | 重新检查主备GPT、分区起止和DTB文件位置；内核/DTB实际成功读取后再排查驱动 |
| mount_root_generic panic | 0701基础镜像无initramfs；普通root=UUID需要相应早期用户态解析路径 | 校验MMC/Btrfs内建；本板采用固定eMMC路径，见下一节 |
| 初始化后重启等待旧PARTUUID | 初始化后观测到GPT分区GUID变化，eMMC及分区仍存在 | 校验mmc0别名后改root=/dev/mmcblk0p2；具体改GUID的飞牛内部程序尚未定位 |
| fan53555 0-0042/0043 -110 | 供体CPU buck在I2C0，鸿合接在I2C6 | 移动目标原生regulator节点至I2C6，保留原有phandle与CPU supply引用 |
| fe1b0000 pin gpio2-18 already requested by febc0000.serial | GMAC0接收引脚与供体UART9冲突 | 关闭供体UART9，并核对SFC/I2S2的其他冲突引脚；这不是两个前置PCIe网口 |
| rfkill_gpio -16 | 供体rfkill占用GPIO0_C4，与鸿合磁盘LED重复 | 关闭供体rfkill，保留实测LED接线 |
| es8328 7-0011反复超时 | 供体ES8388/ES8328并非鸿合I2C3:0x10音频链路 | 先关闭供体，再独立适配正确codec和声卡 |
| 等待ttyAMA0约90秒 | 镜像启用了本板没有的PL011登录实例 | 清理/屏蔽getty@ttyAMA0及serial-getty@ttyAMA0，保留ttyS2 |
| USB/DWC3 -517、约5–7秒输出停止 | -517是延迟探测；并发日志最后一行不是阻塞因果证据 | 分别隔离PHY、DWC3；按原厂固定接线去除供体Type-C SBU/切换图；恢复后上板测试 |
| 日志末尾在DPDK、fsck、DRM或随机半行 | 多次不同末行且心跳可能停止；单条日志不足以定根因 | 使用独立/dev/kmsg心跳、systemd任务/等待点及网络证据；不盲目跳过fsck |
| GPU debugfs节点重名 | 单独重名不等于GPU死锁；关闭Mali的对照也未解决当时故障 | 保留不确定性，不据此修改电压；最终恢复并做真实GPU测试 |
| 前置口只有480M | RTS5411的SuperSpeed上游走fcd00000，不是只靠fc000000 | 启用目标原生USBHOST3_0及fee20000 PHY，三个口逐个测试 |
| USB3盘插着热重启后480M | Hub仍5000M，重新插拔盘后5000M | 保留为已知限制；不自动重置已挂载磁盘；后续比较冷启动及另一USB3设备 |
| 风扇服务反复status=1 | 旧脚本只认识vendor temp-trips，6.18采用thermal cooling-maps | 同时解析两种格式；屏蔽供体pwm-fancontrol，保留内核温控，不解绑驱动 |
| 温控工作队列NULL pointer、pc=0 | 栈在rockchip_system_monitor_thermal_check/notifier路径；不能据此推断硬盘坏 | 停止运行时风扇驱动解绑测试，保存栈，重启恢复；具体悬空回调来源未闭环 |
| Mali设备存在但程序用CPU | 原用户态无有效ARM OpenCL平台，Vulkan是llvmpipe | 私有安装已验证libmali；真实计算/渲染读回；不能宣称Vulkan已修复 |
| 声卡注册但aplay无PCM配置 | 首版MCLK约8.134MHz，不是48kHz需要的12.288MHz | 先设置I2S源，再设置MCLK；最终实测12.288MHz和双耳播放 |
| /data mount dependency failed | 用户把裸ext4改为飞牛MD/LVM/Btrfs池，旧UUID不存在 | 用户确认后清除失效fstab行；保留/vol1；默认data_uuid为空 |
| RKNPU mem region -EBUSY、后面Initialized rknpu | 驱动继续注册不代表计算正确，不能忽略资源警告 | 当前仅确认驱动/负载接口；下一步用匹配RKNN runtime和模型做推理对照 |

本表包含已确认修复和仍未闭环的问题。后续不要将某个排查版本的“关闭设备后能启动”写成“该设备物理损坏”。

## 根文件系统与未初始化硬盘

最新版v13 r2的镜像fstab已只读挂载核对：仅根Btrfs、/boot ext4、/tmp tmpfs，不包含SATA UUID或/data项。`root=/dev/mmcblk0p2` 指向eMMC，前提是DTB的 `/aliases/mmc0=/mmc@fe2e0000` 已校验。

因此设计上允许SATA未初始化甚至未连接时启动系统；此具体场景尚未单独实机启动验证。未初始化盘不能直接作为NAS存储，需要在飞牛网页按提示创建存储池。镜像构建和刷写eMMC流程不负责自动格式化SATA。已有数据盘是否导入，应由用户按飞牛页面确认，不把创建新池当作无损导入。

历史配置中非空data_uuid仅适用于当时的裸ext4布局；不要原样用于新主机。当前/vol1由飞牛管理，工程没有把/data软链接到/vol1。录像脚本仍要求/data是独立挂载点，FnNAS的HDMI采集及录像路径需要后续专门适配，不属于当前音频播放验收。

## 常用只读核查

在SSH或本机终端执行；地址从DHCP/屏幕获取，不假设永远是192.168.1.10。

```sh
uname -a
cat /proc/cmdline
cat /proc/sys/kernel/random/boot_id
uptime
systemctl --failed --no-pager
systemctl list-jobs --no-pager
sudo dmesg | tail -100
sudo cat /sys/kernel/debug/devices_deferred
lsblk -o NAME,MODEL,SIZE,FSTYPE,UUID,MOUNTPOINTS
findmnt /
findmnt /boot
findmnt /vol1
ip -br address
cat /proc/net/bonding/bond0
lsusb -t
cat /proc/asound/cards
aplay -l
amixer -c HongHeES8336 sget DAC
sudo cat /sys/kernel/debug/rknpu/version /sys/kernel/debug/rknpu/load
```

Mali用 `sudo honghe-gpu-check` 核对OpenCL计算和GLES读回。CPU查看 `/sys/devices/system/cpu/cpufreq/policy*/scaling_{driver,governor,cur_freq}`，频率静态截图不足以验证调频，需结合限时负载和温度。USB先确认具体盘的型号/序列号与TRAN，再测试；/dev/sda和/dev/sdb会随插盘顺序变化。

若需读盘测试，先卸载目标盘所有分区，确认不是eMMC/SATA存储池，再以只读方式读取。不要复制某次/dev/sdb命令到另一台机器；不要用写入或格式化证明识别成功。

## 诊断配置如何使用

正常交付仅用 `configs/fnnas/build.json`。`boot-observer.json`、`console-isolation.json`、`cpufreq-isolation.json`、`gpu-isolation.json`、`usb3-chain-isolation.json`、`recovery-cpu-mali.json` 记录不同阶段的隔离策略；它们的基础镜像、旧data_uuid和黑名单必须重新核对，不是可互换的发布配置。

旧 `automatic-diagnostics.json` 依赖早期带initramfs的6.18.18-trim基础镜像；自动脚本主动停在诊断阶段，并不会进入NAS登录。不要套用到无initramfs的0701 c1145镜像。`keep_bootcon`、ignore_loglevel和initcall_debug只用于有目的的对照，正常配置不带这些诊断刷屏项。

一次只更改一个可归因的项目，记录镜像SHA、配置、DTB差异、冷启动/热重启、是否插盘、网线物理口及日志末尾。发生Oops后，即使还能ping通，也应先保存完整栈和前文；不要继续解绑驱动或依赖该次启动来做可靠的读写验收。

## 回退与证据位置

- 音频前实机DTB：`/boot/honghe-recovery/before-analog-audio/board.dtb`。
- USBHOST3修正前实机DTB：`/boot/honghe-recovery/v11-before-usbhost3/board.dtb`。
- fstab旧布局备份：`/etc/fstab.before-native-storage`；当前已不适用于/vol1，不能直接恢复作正常配置。
- 本地完整串口与测试输出：`log/`、`log/validation/`，默认不入Git；没有这些文件时应重新采集，不假装仓库内包含原始日志。
- 版本DTS/DTB、内核配置与包清单：`dts/fnnas/dts-fnnas-6.18-*`。
- 镜像、构建清单、SHA256SUMS、下载耗时：`output/fnnas/`，默认不入Git。
- 发布摘要：[v13验收清单](releases/fnnas-v13-validation.json)。

详细阶段记录：[根挂载](FnNAS-0701-root-mount-fix.md)、[供体清理](FnNAS-0701-board-cleanup.md)、[启动观察](FnNAS-0701-boot-observer.md)、[供电/文件系统/GPU对照](FnNAS-0701-power-filesystem-and-gpu-isolation.md)、[硬件恢复](FnNAS-0701-hardware-restoration.md)、[模拟音频](FnNAS-0701-analog-audio.md)。阶段文档保留当时判断，不将其“待验证”文字当作当前最终状态。

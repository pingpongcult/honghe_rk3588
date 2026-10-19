# 鸿合 RK3588 IP105 构建与硬件验证

2026-10-11 更新。历史故障及逐版本日志已保存至 `old/IP105_BUILD_REPORT_before_20261011.md`。

## 实机结果

- Ubuntu 6.1.99 正常启动，HDMI 输出、UART2 调试串口可用。
- 上方 eth0 为 PCIe3 fe160000，下方 eth1 为 PCIe3 fe150000。两口均已验证千兆链路、ping 与 bond0 主备切换，地址 192.168.1.105/24。PCIe2 fe190000 没有端点，不能认为它是下方网卡。
- SATA：Seagate ST1000LM048-2E7172，约 931.5 GiB，6 Gbps，SMART 通过。现有 ext4 UUID `76da69fd-8828-4c8f-8bc5-dd368bfb0fe2` 自动挂载 `/data`，读写测试通过。录像目录 `/data/recordings`，原有数据保留。
- 风扇：PWM12、20 kHz，用户确认调速有效；保留内核温控，修正超出档位范围的冷却状态。测速回读仍为 0。
- 模拟音频：原厂采用 ES8316 驱动绑定，I2C3/0x10；用户确认耳机测试音。卖家标称 ES8336，芯片丝印未核实。麦克风真实录音待测。
- COM：UART7 ttyS7 驱动已加载，DB9 实际收发与电气类型待测。
- HDMI 输入：原生 HDMI RX 注册但未检测到前置信号。前置另有 LT6911UXC HDMI 转 MIPI 接收链路，本次恢复 I2C4、CSI/CIF、I2S3 及原厂图连接，仍需上板验证采集和录像。
- PoE 供电、后置 OPS 信号及 FnNAS 上板启动尚未验证。

## 风扇异常与修正测试方式

此前在运行中解绑/重绑 PWM fan 驱动后，厂商 thermal notifier 调用 NULL 指针，内核 Oops，systemctl/SSH 等待。调用栈为 rockchip_system_monitor_thermal_check → rockchip_system_monitor_thermal_update → blocking_notifier_call_chain，PC 为 0。重启后恢复。

后续不再热解绑、重绑或卸载风扇驱动，仅正常启动使用温控。临时 PWM 输出成功不能视作驱动支持安全卸载。

## 构建流程及证据

`Build.ps1` 调用一键 Python 入口，上传到服务器各版本独立 runs 目录，避免修改运行中的构建源码。构建从原始镜像开始，Ubuntu 使用有效 GPT，为录像软件增加 2 GiB 空间；文件系统 UUID 独立生成，fstab 与 extlinux 保持一致。

设备树保留各自内核绑定，仅迁移板级引脚与连接，媒体图端点需存在且双向对应。配置包括静态双网口主备、串口、SATA UUID 挂载、模拟音频首次初始化及 Ubuntu 录像工具。原厂 Loader/U-Boot/Trust 注入后逐字节回读。

实跑修正了 chroot 缺少 /dev、基础镜像空间不足、dpkg 配置文件提示阻塞，以及 FnNAS 原始镜像重复 loop 挂载冲突。构建安装软件包时禁止启动 chroot 内服务，签名验证失败则停止。

输出镜像、SHA-256、日志、输入文件哈希、适配 DTS/DTB、原厂/基础 DTB、内核配置（源镜像提供时）和软件包清单。软件源会随时间更新，这提供可追溯的构建，不保证不同日期产物字节完全一致。

离线检查覆盖 GPT、ext4、Btrfs、UUID、启动脚本/initrd、关键 DTB、Shell 语法、systemd 网络服务、NetworkManager 权限、静态地址和引导回读；这些检查不等于新镜像已上板启动或 HDMI 输入录像已验收。

原厂备份、旧镜像和 SATA 数据均保留。111 个旧脚本已校验归档并删除，清单见 `scripts/archive/legacy-root-20261011-manifest.json`。

## v12 当前产物

两套镜像均已完成完整构建及离线校验，远程输出位于 `/data/disk_sea/logcode/honghe_rk3588/output/`。两套本地镜像均已下载并通过 SHA-256 校验，保存至 `output/ip105/`；设备树及软件包清单按版本保存。

- Ubuntu：`ubuntu_22.04_honghe_rk3588_ip105_v12_av.img`，SHA-256 `5eded22703a45a8f552a6923b95a46db9194272505370a7b7366d625b5b1c9a4`。
- FnNAS：`fnnas_honghe_rk3588_ip105_v12_av.img`，SHA-256 `7fab90672e109c441b2dbff8a25fc95f6969a9317e97382e3094cec104f5d0ca`。

Windows 下载入口增加 `-FetchOnly`，支持仅获取已有产物；使用压缩传输，解压后验证原始 SHA-256，再交付 `.img` 文件。

## v13 HDMI 芯片初始化修正（2026-10-11）

Ubuntu 禁用原厂未启用的 SD 控制器 fe2c0000，解除 GPIO4_D4/D5 与 LT6911 插入检测/供电冲突；eMMC 使用 fe2e0000，保留启用。恢复原厂 HDMI 供电 GPIO1_B2，按实测复位物理电平修正 LT6911 reset-gpios 为 ACTIVE_LOW。冷启动确认芯片 ID 0x0417、固件 0x23071001，媒体图和热插拔正常加载。v13_hdmi 已完成新镜像构建和只读检查，设备树及软件清单已保存。

源设备重新插拔后，驱动目前仍检测为 3840×2160/60Hz、8 lanes；用户已调整分辨率，尚需核实实际活动信号与缓存/热插拔结果。未生成并验证有效录像，不能报告 HDMI 录像通过。当前工作区录像脚本新增子设备时序检查、媒体图格式设置和 1080p 限制，此脚本变更晚于 v13 构建，后续验证完成后需构建新版本纳入镜像。

## 1080p 实录验证与 v14_capture

2026-10-11 信号源调整后，Windows 有源信号与 LT6911 检测均为 1920×1080/60Hz（148493000 Hz）。`honghe-record` 配置 LT 子设备、DPHY/CSI 媒体格式及 CIF NV12，使用 GStreamer x264 编码，以 Ctrl+C/EOS 结束。`/data/recordings/hdmi-1080p-validation.mkv`：1920×1080、H.264、30fps、11.783294 秒、354 帧、11886739 字节；抽取第3秒 PNG 并人工检查，Windows 桌面和任务栏正常。证据保存在 `log/validation/hdmi-1080p-recording-20261011.txt` 和 `hdmi-1080p-validation.png`。

v14_capture 已从原始基础镜像重新构建并通过离线校验，纳入已实测采集脚本和 v13 设备树修正。当前未安装 MPP GStreamer 编码插件，使用 CPU x264；未验证4K双MIPI合并、长时间录制或HDMI音频。

第二段连续测试：34.799930 秒、1045 帧、34458973 字节，CPU 温度约39°C。开始采集的首帧附近出现 CSI ECC/CRC/帧同步及 size err，随后约35秒没有新增错误；短片可解码，不据此宣称长期无丢帧。用户回复播放后又录制约12秒，截帧可见图片查看窗口；HDMI ALSA 48kHz/S16LE/双声道读到192000帧，但幅值峰值1、RMS0.48，接近静音，音频仍未验收。

最终 v14 Ubuntu 镜像已下载、解压并核对 SHA-256：`cc6ee5c0b7f5cee9d00aabd1fc9493f713fc52e2d3fc50cca329d1d11dbc61c4`，4883218432 字节，路径 `output/ip105/ubuntu_22.04_honghe_rk3588_ip105_v14_capture.img`。下载入口实测处理磁盘不足：保留已完成压缩包，把 v13 旧镜像迁至 D 盘并核对原哈希，然后 FetchOnly 复用压缩包成功。新入口支持 OutputDir 与空间预检。v14 新镜像本身尚未重新烧录上板，实机验证的是相同 DTB、录像脚本及软件在当前已启动系统中的运行。

## HDMI 音频和 v15_audio（2026-10-11）

用户确认 HDMI 输出测试音已播放后，48kHz/S16LE/双声道采集288000帧，峰值24898、RMS3968.1，确认实际音频信号。驱动 audio_present/audio_sampling_rate 仍为0，不以该字段判断有效性。

补装 gstreamer1.0-alsa，并加入构建软件依赖；录像管线明确指定输入采样格式。`hdmi-av-validation.mkv` 实录9.631333秒、9558595字节，H.264 1920×1080/30fps + AAC 48000Hz双声道，解码音频峰值26722、RMS4217.3。证据 `log/validation/hdmi-av-validation-20261011.txt`；本地保留 MKV 和原始 WAV。确认视频与音频共同封装及正常结束，不据此宣称音画同步误差或长期稳定性已经验收。

v15_audio 已完成构建、离线校验及下载，包含 ALSA 插件和显式音频参数。新增插件文件校验也已在只读镜像上运行通过。下载指定 D 盘 output，避免 E 盘容量不足。

完整镜像：`D:\logcode\honghe_rk3588\output\ubuntu_22.04_honghe_rk3588_ip105_v15_audio.img`，4883218432字节，SHA-256 `83bff6bab3d3f7c885728a7f9c35fdb1e96130412a3af6309db8bd50ece5f820`，本地解压后已匹配。DTS/DTB、内核配置和软件清单保存在项目 `dts/dts-ubuntu-6.1.99-v15_audio/`。新镜像尚未整体重新烧录；当前主机同一 DTB 与录像脚本已经实录验证。

## v16 DHCP 与 FnNAS 核对（2026-10-11）

当前Ubuntu主机已在线从静态IP105切换到 DHCP，获得192.168.1.7/24，网关192.168.1.1；重新SSH连接通过。NM bond0 profile 为 ipv4.method=auto，清除静态地址、网关和DNS，dhcp-client-id=mac；旧配置备份 `/root/honghe-poe-bond.pre-dhcp.nmconnection`。HDMI /dev/vcs1 实际文本中已检查到 `HongHe IP (DHCP): 192.168.1.7/24`，显示服务active。证据 log/validation/dhcp-live-20261011.txt、dhcp-hdmi-console-20261011.txt。

FnNAS旧v12只读核对：Debian12、6.18.18-trim ARM64未压缩Image、Btrfs根、ext4 boot、NM daemon/nmcli存在；CONFIG_BTRFS_FS、eMMC控制器、PCIe、SATA、PWM_FAN、PWM_ROCKCHIP具备，r8169、bonding及PCIe3 PHY模块存在。官方 network_service 服务保留，暂未实测它与自定义bond的运行时协作。FnNAS原生风扇五档最大100，将对应最高档改为255，保留五态热控映射。

v16两套镜像已完成构建，使用 DHCP、屏幕显示服务及现行网络验证。输出改用dhcp命名；旧目录/工具文件名含ip105仅为历史路径。没有烧录FnNAS到主机，不将离线检查通过写成实机启动验证通过。

重启验证：Ubuntu再次由 DHCP 获得192.168.1.7/24，显示服务与网络服务均active，/data自动挂载；HDMI /dev/vcs1 检查到租约文字，用户也确认屏幕为192.168.1.7/24。当前接口注册顺序为eth0 GMAC、eth1/eth2 r8168，脚本按驱动发现前置网卡，bond实际成员仅eth1、eth2，活动eth2；不依赖网卡编号固定。

两套v16已完整构建，原校验通过；新增 FnNAS 校验器再次在只读镜像上确认 ARM64 Image、6.18.18-trim 模块目录、r8169/bonding、Btrfs/PWM_FAN配置、PCIe双控制器data-lanes与最高风扇档255，返回0。证据 `log/validation/fnnas-v16-dhcp-offline-20261011.txt`。官方FnNAS部分systemd unit有可执行位，校验器给出警告但解析继续，保留官方服务未调整。FnNAS系统和原厂引导、数据盘均未实机覆盖。


v16_dhcp 两套完整镜像均已下载、解压并匹配服务器 SHA-256，一键构建入口返回0。保存位置 `C:\Users\ADMIN\honghe_images\`：

- Ubuntu：`ubuntu_22.04_honghe_rk3588_dhcp_v16_dhcp.img`，SHA-256 `2f8c468c561bc63d029cf8096d8bb7963405a7ef8869d103fbbe13dc611d1777`。
- FnNAS：`fnnas_honghe_rk3588_dhcp_v16_dhcp.img`，SHA-256 `9acab1302493e73e56658b75b57b8f9856d48c87146724e82b0087c71d929829`。

版本对应 DTS/DTB 和软件清单保存于项目 dts 目录；构建日志、输入哈希和输出哈希保存在镜像目录。完整新镜像未覆盖当前系统，FnNAS 的实机启动与 NAS 服务仍待验证。


## FnNAS 首次实机启动与 v17（2026-10-11）

用户烧录后提供6.18.18-trim早期日志，报告始终停在约0.765秒的电源域与spi2.0 supplier消息；日志末尾被截断。192.168.1.7的SSH端口未响应。-517为延迟探测，不能仅凭此消息认定具体阻塞点。

核对供体与原厂树发现确定的板级差异：两颗CPU big cluster的rk8602/rk8603分别位于I2C6地址0x42/0x43，而供体位于I2C0。v17迁移两节点到I2C6，保留调压器phandle和CPU供电引用、内核自带控制器绑定及约束；采用原厂I2C6引脚，禁用供体I2C6 RTC/Type-C及不用的I2C0。RK806 SPI引脚和中断与原厂一致，驱动内建，暂未盲目移除电源域依赖。

v17_i2c6_debug 构建及离线校验通过，增加CPU调压器路径校验；启动参数加入loglevel=8、ignore_loglevel、initcall_debug、keep_bootcon、printk.time=1，仅用于定位。修复是否足以解决停机问题仍待上板日志。普通构建默认不带详细日志；configs/fnnas-debug.json 可重现调试镜像。


用户确认烧录为v16，补充完整日志显示内核已进入initramfs（systemd-udevd 252.39），并非一直停在0.765秒。0-0042和0-0043读取chip ID超时，直接支持CPU调压器总线错误的判断；同时GPIO2_C2被供体UART9（febc0000.serial）占用，导致OPS GMAC0申请引脚失败。v18_i2c6_gmac_debug进一步禁用供体UART9，追加离线校验；构建和文件系统/引导/供电映射检查通过。


v18完整镜像保存至 `output/ip105/fnnas_honghe_rk3588_dhcp_v18_i2c6_gmac_debug.img`，3951034368字节，SHA-256 `123e7ecc077b1ab108f8ae13dac40154f7bcd515faad54c0e9fc3e9ae995f983`，与服务器构建清单一致。通过有旧/新完整SHA保护的差异传输取得，与完整下载镜像字节相同；v16原文件保留。尚待用户烧录后验证实机启动与NAS服务。


## v19 串口接管对比（2026-10-11）

用户报告v18日志最后约3.58秒，UART2输出forbid DMA for kernel console后无后续，HDMI未见登录。局域网ICMP和22/5666/80/8080扫描未发现设备联网。用户无法在U-Boot打断，准备完整对比镜像。v18的keep_bootcon使早期console继续保留，日志中出现重复输出；尚不能认定它就是卡死根因。v19_console_debug保持设备树与v18字节一致，只去掉keep_bootcon，保留详细initcall/printk日志；configs/fnnas-debug.json同步更新。构建与离线校验通过，实际启动结果待用户验证。


v19完整镜像已保存至output/ip105，3951034368字节，SHA-256 `fd459931f35ef6faf5489e6d3430bed9b4218c8a587a51ffb81621ae346bf24b`与服务器清单匹配。v18/v19适配DTB的SHA-256均为 `8dfefcd5a23c347c1006a16f7288bc925926d81e85abfc875d8f89576a49d5e2`，确认此次未改变硬件接线配置。


## v20 早期串口隔离（2026-10-11）

用户确认v19确实停在1.705358秒的不完整c字符，串口配置正常，HDMI无画面。移除keep_bootcon未解决现象，不能认定是它造成卡死。新一轮局域网扫描仅发现网关/其他电脑/109，未发现FnNAS上线。

v20保留I2C6和UART9/GMAC修正，使用专用配置临时禁用serial@feb50000正式UART2驱动，移除stdout-path和console=ttyS2，显式earlycon继续轮询同一UART；keep_bootcon保留早期console，clk_ignore_unused防止未被正式驱动接管的UART时钟关闭。此测试隔离正式串口接管与时钟路径，不代表已经证明根因；没有ttyS2登录，只观察内核后续日志及联网状态。普通构建默认保持UART2正常启用。

构建与离线校验通过，校验器明确识别early-only标记，并检查必要参数与无ttyS2正式console；未放宽普通镜像串口检查要求。实机结果待用户启动测试。


v20完整镜像已保存至output/ip105，3951034368字节，SHA-256 `f86c9029084ea7e709f6b7ac385cdc83d10c0ed05dcc5a5058a7e3a26dbb0f51`与服务器清单匹配。


用户随后提供SPL/BL31阶段日志，最后为INFO: idle_st=0x2，尚未看到U-Boot主程序和Starting kernel，不能据此归因FnNAS UART2。只读核对本地v19、v20及Ubuntu v16，Loader（sector64..16383）、U-Boot（sector16384..24575）、Trust（sector24576..32767）与原厂备份逐字节一致。证据log/validation/fnnas-v20-prekernel-bootloader-20261011.json。当前尚待确认日志是否完整及完全断电启动结果；没有据此替换或重新生成引导文件。


## 完整日志复核与 v21 / v22（2026-10-11）

用户确认前期串口线松动，并提供log目录中的COM15记录，当前烧录v20。此前根据不完整串口输出做出的串口驱动/接管故障假设没有证实，撤回“去掉keep_bootcon未解决卡死”这一软件结论，恢复正常UART2。最新完整日志为 `[com COM16]  (2026-10-11_115559)  COM15  (USB-SERIAL CH340K (COM15)).log`。

直接证据：6-0042和6-0043探测均返回0；SATA1以6Gbps链接ST1000LM048-2E7172，/dev/sda约1TB；eMMC分区p1/p2识别并Run /init。此时尚未见Btrfs根切换或/data挂载完成，不能报告FnNAS读写/挂载或NAS服务通过。

GMAC日志明确GPIO2-8被fe2b0000.spi占用。静态引脚核对发现SFC与I2S2都与GMAC重叠，而原厂均禁用。v21禁用这两节点并恢复正常UART；离线检查新增两节点状态校验，适配器新增启用设备的GMAC引脚重叠拒绝规则，生成DTB验证通过。

记录最后为HDMI QP I2C注册及display_connector初始化；HDMI/VOP probe返回0不能代表DRM绑定完成、实际画面或完整启动。v22_headless只作显示链路隔离，保留v21板级修正，临时禁用display-subsystem、VOP及HDMI0/1，无HDMI画面是预期。普通镜像不启用headless。两版已构建并通过离线检查，实机结果待用户验证。


本地完整镜像均位于output/ip105，3951034368字节，哈希与服务器构建清单一致：v21_pinmux=`f441d3fd573fa0f4c6e662602a36d0e6952871b62862c6777b0580515dc48cd8`；v22_headless=`726fc68be4591ca2aeb86a4309e41cf9944366185c5fc76c379596327f6786d1`。

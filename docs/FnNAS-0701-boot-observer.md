# FnNAS 0701 v05：进入 systemd 后无新输出的诊断

v04 的串口记录已进入 systemd，原音频读寄存器超时、rfkill 冲突和 ttyAMA0 等待不再出现。日志在约7秒附近最后报告 GPU debugfs 重名、发现启动分区与 SATA、保存随机种子完成，然后连续数分钟不再追加。

这不足以认定 GPU 为根因，也不足以认定系统已经启动成功。旧的7/9地址没有取得可识别的SSH或HTTP响应，无法据此进行在线诊断。

v05 保持 v04 的内核、设备树策略和驱动启用范围，增加独立启动观察服务及详细日志。普通 `configs/fnnas/build.json` 不启用观察服务；仅 `boot-observer.json` 设置 fnnas_boot_observer=true。

观察服务使用 DefaultDependencies=no、Type=simple，在 coldplug 和模块加载服务之前启动，不等待网络或 udev-settle 完成，不要求串口输入。每10秒输出一次 `[HONGHE-BOOT] HEARTBEAT`、uptime和systemd任务，约每30秒额外输出进程状态/内核等待点、模块列表和延迟探测列表。systemctl、ps、读取模块列表等子命令有3秒超时；程序约4分钟后结束，不阻断正常启动。

启动参数增加 initcall_debug、loglevel=7、systemd.show_status=1、systemd.log_target=console、udev.log_level=debug。没有再次启用 keep_bootcon，没有切到 initramfs 救援 shell，没有关闭其他设备，也没有自动重启或解绑驱动。

烧录后保持上电至少三分钟，保留从上电开始的完整串口文件。重点看心跳是否持续、systemd还在等哪些任务，以及哪个驱动 initcall/probe 只有开始而没有返回。若心跳继续，优先分析服务/设备等待；若心跳与所有其他输出一同消失，还需结合最后探测记录分析内核或I/O阻塞，不能仅凭最后一行断定设备故障。

成品位于当前工程 output/fnnas，文件名为 `fnnas_honghe_rk3588_dhcp_v05_fnos0701_boot_observer.img`。这是诊断版本，启动问题尚未确认解决；生成时执行离线完整性与服务依赖检查，烧录后再分析实际结果。

## v05 最新实机记录（2026-10-20）

记录文件为 `log/[com COM16]  (2026-10-19_235419)  COM15  (USB-SERIAL CH340K (COM15)).log`，分析最后一次启动，不混用前面的追加记录。

- root=PARTUUID 已生效，Btrfs 根文件系统启动到 systemd，先前根挂载 panic 未重现。
- 两张 PCIe RTL8168h/8111h 已分别识别为 eth0/eth1；SATA 型号 ST1000LM048-2E7172 已发现。尚无本次联网与 `/data` 挂载完成证据。
- 两路 HDMI 已绑定 DRM，随后报告 `Cannot find any crtc or sizes`；当前日志没有可用显示模式证据，不能据此认定显示驱动造成整机停止。
- GPIO IR 与 USB xr_serial 已识别，后者为 ttyUSB0；不等同于调试 UART 的接收方向已经正常。
- 观察服务 round=0 在 uptime=5.50 输出完任务、模块和延迟探测列表；日志约7.01秒后未追加，也未见 round=1。第一轮进程状态在停止前采样，不能用于断言7秒后的具体阻塞位置。
- 停止前两个 fsck 单元刚开始，对应启动分区与 SATA；没有 fsck 失败或结束记录，最后一行不足以确认磁盘故障。
- Plymouth 在6秒前启动，并存在接管控制台的可能。心跳与串口输出一同消失仍不能单独证明硬锁死，需要结合 HDMI、DHCP/网络证据，或使用不经 Plymouth 的独立诊断输出做对比。

目前根因尚未确认。不要仅根据最后一行禁用磁盘或 GPU，也不要把离线完整性检查通过视为实机启动通过。

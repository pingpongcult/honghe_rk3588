# FnNAS 0701 v06：排除启动画面接管控制台

v05 在约7秒处停止输出，用户同时反馈网口灯不亮。网卡已在内核日志中枚举，但链路、DHCP、NAS服务均未确认完成；不能据此宣称系统可用。Plymouth 已启动，现有日志不足以区分控制台中断与内核停滞。

本版本仅改变诊断输出策略：保留 v05 的内核、设备树与外设启用范围；屏蔽 Plymouth 服务并附加 plymouth.enable=0、rd.plymouth=0，观察服务另起独立计时进程，每2秒向 /dev/kmsg 写入 `[HONGHE-PULSE]`。每10秒的原任务诊断保留，子命令超时增加强制结束期限，减少单条诊断命令阻塞后续输出的可能。

独立脉冲不等待 systemctl、ps 完成，但仍依赖内核调度、文件系统读写和 UART 控制台。如果也停止，仍须结合其他证据判断，不能仅凭心跳消失证明硬锁死。该镜像不修改磁盘检查策略，不格式化 SATA，不关闭温控，不通过运行时解绑驱动测试。

独立配置：configs/fnnas/console-isolation.json。普通 configs/fnnas/build.json 不启用这些诊断服务。构建例：

```powershell
.\Build-FnNAS.ps1 -Version v06_fnos0701_console_isolation -Config configs/fnnas/console-isolation.json
```

成品文件：output/fnnas/fnnas_honghe_rk3588_dhcp_v06_fnos0701_console_isolation.img。

烧录后保持上电至少一分钟，保存从上电起的完整串口文件；重点检查脉冲是否超过 uptime=15 秒、是否仍有 fsck/udev 等待、是否获得网络链路。离线验证仅确认镜像完整性和配置一致性，实际启动结果待实机确认。

离线构建、Btrfs/ext4 文件系统检查、引导区读回、观察服务依赖和 Plymouth 屏蔽检查通过。完整镜像下载33.54秒，本地哈希读回2.56秒，SHA-256：`06eadcc4794e45727398170b4c0adb54b99c317b3fe4f87482bb88f30f0123e4`。本地主/备GPT CRC与分区表一致性检查通过。实机结果待确认。

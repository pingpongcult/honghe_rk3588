# FnNAS 0701 v04：systemd 启动等待与供体外设清理

读取 `log/[com COM16]  (2026-10-19_235419)  COM15  (USB-SERIAL CH340K (COM15)).log`，确认 v03 已使用正确 PARTUUID，进入根文件系统和 systemd。新日志持续追加到90秒附近，表明先前贴出的 rfkill 行并非最终输出位置。

本次确认的项目：

- Orange Pi 供体 `/rfkill` 的 WLAN shutdown GPIO 为 GPIO0_C4，与恢复的鸿合 `/leds/disk` 相同。rfkill 探测返回 EBUSY (-16)。禁用该供体 rfkill 节点，保留鸿合指示灯。
- 供体 `/i2c@fec90000/audio-codec@11` 兼容 ES8388/ES8328，和鸿合 ES8336/ES8316 的实际接线不同。日志反复报 `es8328 7-0011` 寄存器访问超时 (-110)，同时 udev-settle 等待。v04 禁用该 codec 和供体 Analog 声卡 `/sound`；不把它作为鸿合声卡使用。FnNAS 模拟音频需后续按6.18内核绑定单独移植。
- 基础系统启用了本板没有的 ttyAMA0 登录服务，日志显示等待90秒。v04 清理它的 getty wants 链接并屏蔽 getty/serial-getty 两个 ttyAMA0 实例；保留 ttyS2 的1500000串口登录。

没有把 GPU debugfs 重复节点提示当作系统卡死证据，也没有因此禁用 GPU 或显示。没有屏蔽 udev-settle 来掩盖设备探测问题。没有运行时解绑驱动。

本版保持 v03 无initramfs时采用PARTUUID的修正。新设备树状态、串口服务屏蔽、内核/模块一致性、文件系统、GPT、原厂引导区均由离线检查核对。仍需上板观察能否进入登录及网络服务；本版不是全部接口验收完成的稳定版。

成品文件名：`fnnas_honghe_rk3588_dhcp_v04_fnos0701_board_cleanup.img`。完整镜像最终复制到当前工程 `output/fnnas` 并核对 SHA-256，配套保存构建日志、清单和 DTS。修改仅属于 FnNAS 独立流水线；Ubuntu 稳定资产和 Armbian 源码不参与此修正。

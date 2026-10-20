# FnNAS 0701 v07：CPU 调频单项对照

v06 实机 HDMI 已亮，DRM 建立 fb0；Plymouth 已屏蔽。完整日志仅出现 uptime=5.67 的第一条 HONGHE-PULSE，约7.35秒后不再追加。此结果不支持单纯由 Plymouth 接管串口的解释，但还没有证明具体驱动或硬件故障。两个 fsck 单元开始执行，没有失败或结束证据。

停止前 CPU4/CPU6 从1008MHz改为1200MHz。匹配的内核配置为 CONFIG_CPUFREQ_DT=m、默认 governor 为 schedutil。v07 仅在 v06 启动参数基础上追加 module_blacklist=cpufreq_dt 和 modprobe.blacklist=cpufreq_dt，阻止 cpufreq_dt 模块加载，排除 CPU 自动调频这一个变量。它不主动设置新的电压或频率；实际运行频率须在成功启动后核对，不能假定必然固定为某个数值。

内核、设备树和外设启用范围保持 v06；不跳过 fsck，不格式化或修复 SATA。GPU 自身调频没有在本次一并禁用。该镜像为诊断用途，不能用作CPU性能或完整温控验收。Ubuntu稳定构建不受影响。

构建入口：

```powershell
.\Build-FnNAS.ps1 -Version v07_fnos0701_cpufreq_isolation -Config configs/fnnas/cpufreq-isolation.json
```

镜像输出 output/fnnas/fnnas_honghe_rk3588_dhcp_v07_fnos0701_cpufreq_isolation.img。烧录后保持上电至少一分钟，记录 HONGHE-PULSE 是否继续及网卡是否建立链路；如仍停止，不能继续将 CPU 调频当作已确认根因。

离线核对：镜像中的实际模块名确为 cpufreq_dt，两套启动入口 boot.cmd/extlinux.conf 均带黑名单参数；v06/v07 DTB逐字节一致。文件系统、主备GPT及SHA-256校验通过，SHA-256为 `72b9d2906ac59376325352da4f20f46f8407843e93f2abccb35dfa3185e44d03`。尚未上板验证。

## v07 第一份实机日志

已核对启动参数包含 cpufreq_dt 黑名单，原 CPU4/CPU6 自动切换频率日志不再出现。心跳出现 round=0（uptime=5.42）和 round=1（uptime=7.46）；此后当前文件没有 round=2。启动分区 fsck 已完成并成功挂载 `/boot`，udev-settle 已完成，local-fs.target 已达到；最后启动了 GPIO/LED/风扇初始化和 DPDK 等服务，日志停在 DPDK 完成消息的半行。SATA fsck 未见完成记录，但这不等于它造成全机停顿。

检查供体服务脚本：set_gpio-init 从 `/boot/board.json` 读取 gpio 数组，本镜像已写入空数组，不应再设置供体 GPIO；pwm-fancontrol 同样从 board.json 读 fan 配置，当前未提供供体风扇条目。不能仅凭服务名推断发生了错误引脚写入。Mali 固件服务会建立 RK3588 固件符号链接，是否相关仍待进一步证据。

当前不能把 CPU 调频认定为唯一根因；也不能因为最后一行是 DPDK 就认定 DPDK 导致停止。下一步需先确认日志是否持续追加及网络链路状态，再选择下一项隔离。

# FnNAS 0701 v09：USB3/DP PHY 链路隔离

v08_r1 在Mali未加载、CPU调频未启用时仍停止，HDMI输出与启动分区fsck均已执行。用户确认一分钟无后续串口输出、网口不亮。先前1253基础镜像的独立initramfs诊断曾在显式加载 phy_rockchip_usbdp 后停止；0701几版日志则在第一轮心跳里持续列出 fc000000.usb、fc400000.usb 等待 fed80000.phy/fed90000.phy 的延迟探测。不同基础版本的结果不能直接互相代替，但提供了下一条具体对照路径。

v09基于v08_r1，仅使用现有独立诊断开关停用两路USB3 DWC3控制器和它们依赖的USB/DP PHY节点：/usb@fc000000、/usb@fc400000、/phy@fed80000、/phy@fed90000。控制器与PHY一起停用，避免只关供体却留下消费者不断等待。CPU调频与Mali仍按v08诊断配置关闭。

HDMI/VOP、两路前置PCIe RTL8111H、GMAC和SATA不变；独立EHCI/OHCI USB2控制器保留。此次不修改电压、文件系统检查策略，不格式化实机磁盘，不将USB3不可用视为最终产品配置。

```powershell
.\Build-FnNAS.ps1 -Version v09_fnos0701_usb3_chain_isolation -Config configs/fnnas/usb3-chain-isolation.json
```

镜像为 output/fnnas/fnnas_honghe_rk3588_dhcp_v09_fnos0701_usb3_chain_isolation.img。烧录后保持上电一分钟，观察 HONGHE-PULSE 是否越过15秒、是否出现网络链路和登录；保存完整日志。如果仍在同阶段停止，不能将USB/DP PHY定为根因。

## 对照记录

| 版本 | 新增对照 | 实机结果 |
| --- | --- | --- |
| v05 | systemd前置任务观察 | 约7秒后无输出 |
| v06 | 关闭Plymouth、独立kmsg心跳 | HDMI亮，心跳未持续 |
| v07 | 禁用CPU调频模块 | /boot挂载、udev-settle完成；心跳到7.46秒后停止 |
| v08_r1 | 关闭Mali 3D核心 | HDMI与启动分区fsck正常；约7.57秒后停止 |
| v09 | 关闭USB3/DP PHY及DWC3链路 | 实机完成启动，DHCP、Web、SSH和/data读写通过 |

前三条隔离都未使系统完成启动，因此不将CPU调频、Mali或Plymouth认定为已确认根因；这些功能最终应逐项恢复，而非永久关闭后称为完整适配。

离线验证通过：主备GPT、文件系统检查、启动引导区、服务检查和SHA-256一致。与v08_r1相比DTB仅上述四个status与两项chosen标记变化；HDMI、网卡、SATA节点及其他属性逐项一致。SHA-256：`455c3eefa07d9062d7e877a3222506240e320486486fe6d89384556e3978fbe2`。实机结果待确认。

## v09 实机启动与在线修复（2026-10-20）

- 串口持续心跳超过95秒，显示 Startup finished in 30.016s；出现FnNAS登录提示。
- bond0通过eth1建立链路，DHCP取得192.168.1.10/24；管理页面 http://192.168.1.10:5666 实测HTTP 200，启用SSH后可登录。
- SATA以 /dev/sda、ext4 挂载 /data，实机新增临时4MiB文件经过fsync、读回SHA-256比对后删除，结果通过；smartctl -H报告PASSED。原有数据未格式化或删除。
- 周期风扇旧脚本强制读取厂商 rockchip,temp-trips；实机journal确认因此FileNotFoundError反复退出。FnNAS独立脚本现支持标准thermal-zones/cooling-maps，解析trip phandle、温度/回差与冷却级别，以保守上限保证不会低于温控要求。无法解析时先请求PWM255并报错。
- 实机部署前已备份到 /var/backups/honghe/fan-mainline-20261020。屏蔽供体 pwm-fancontrol.service，避免缺少供体board.json fan数组导致失败。原生内核温控仍保留，未解绑任何驱动。
- 当前周期风扇active/running、NRestarts=0；六秒采样为PWM255约2秒、随后140；20秒后回到低温idle PWM0。周期仍为300秒、通风20秒，高温取温控下限和周期策略的较大值；未做高温负载和完整300秒周期实测。
- 实机当前温控表解析为[(53000,1),(63000,4)]，对应等级[0,80,140,200,255]，已包含回差的保守边界。测速在低温停转时读0，不据此确认测速线有效。
- 已停止并禁用本次临时观察服务，减少串口持续刷屏。

风扇修复已写入维护源码与后续构建，但现有v09镜像文件保持原哈希，未重新打包；重新刷该原始v09仍包含旧风扇脚本，需部署更新或构建新版本。离线解析报告为log/validation/fnnas-mainline-fan-table.json，实机结果为fnnas-v09-live-fan-network-storage.txt。

目前只定位到USB3/DP PHY与DWC3链路范围；尚未拆分是具体哪个PHY/控制器或配置问题。CPU调频、Mali和USB3仍处于诊断关闭状态，需要后续逐项恢复与验收，不能把本次成功称为完整硬件适配完成。

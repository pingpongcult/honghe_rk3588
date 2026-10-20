# FnNAS 0701：ES8336 兼容音频链路验证

2026-10-20，鸿合 E088 RK3588，内核6.18.18.c1145-trim。

## 验收结论

实机已注册 `HongHeES8336` 模拟声卡，I2C3地址0x10绑定 `es8316` 驱动；48kHz、16位、双声道文件完成播放。先左声道3秒，再右声道3秒，用户已确认两边都有声音。音量保存与恢复测试通过。

这里的ES8336是设备标称与声卡命名，设备树沿用原厂 `everest,es8316` 兼容标识；未通过拆机或芯片型号寄存器另行核实丝印。Linux上游ES8316驱动也包含ES8336平台的兼容使用；[驱动源码](https://github.com/torvalds/linux/blob/v6.18/sound/soc/codecs/es8316.c)。

麦克风输入、HDMI输入音频、其他采样率和长时间播放尚未实测；不能将ALSA列出capture设备等同于麦克风录音验收。Ubuntu历史播放结果与本次FnNAS验收分别记录。

## 问题及修复

供体板使用I2C7:0x11的ES8388/ES8328。先前为避免启动超时禁用了供体模拟声卡，所以系统只列出hdmi0和hdmi1。鸿合原厂实际配置是I2C3:0x10的ES8316兼容芯片，使用I2S0（fe470000）。

新增 `builds/fnnas/src/adapt_fnnas_audio.py`，作为目标原生DTB适配之后的独立音频步骤：

- 启用I2C3与原厂I2C3m0引脚，加入0x10音频节点。
- 用simple-audio-card连接I2S0与codec，CPU提供BCLK/LRCK，mclk-fs=256。
- 保留FnNAS的CRU、I2S时钟/复位及DMA命名空间，仅移植原厂pinmux和耳机检测GPIO1_D5。
- 借用目标供体codec中已存在的原生I2S0 MCLKOUT引用，不拷贝Ubuntu内核的时钟ID。
- 关闭供体外接音频功放，避免控制不存在的板级功放GPIO。

初版虽然注册声卡，但MCLK约8.134MHz，ALSA报告无可用PCM配置；不能算播放成功。修正为先预设I2S0 TX/RX时钟源，再配置codec MCLK。实测驱动把源时钟取整至24.576MHz，分数级输出准确12.288MHz；48kHz播放随后通过。

## 音量与开机恢复

`honghe-audio-init.service` 在sound.target和alsa-restore之后运行，并最多等待20秒让模拟声卡注册，使用声卡ID查找，不硬编码card0。mainline路径只初始化实际存在的控制项：

- Headphone=100%（内部增益0dB）；
- Headphone Mixer=30%（硬件取整为3，-7.5dB）；
- DAC=90%（173，-9.5dB）；
- 左/右Headphone Mixer DAC开关均打开。

调用 `alsactl store HongHeES8336` 保存状态，后续通过恢复状态保留用户音量。已把DAC临时调至0%，再重启初始化服务，确认两路恢复至173，服务Result=success、ExecMainStatus=0。没有播放开机提示音。

```sh
cat /proc/asound/cards
aplay -l
amixer -c HongHeES8336 sget DAC
aplay -D plughw:CARD=HongHeES8336,DEV=0 /path/to/audio.wav
sudo alsactl store HongHeES8336
```

测试音位于实机 `/tmp/honghe-headphone-test.wav`，重启后会清除。它是6秒、48kHz双声道，前半仅左440Hz，后半仅右660Hz。测试播放命令退出0，用户听音确认已记录；未以软件返回成功代替实际听音。

## 构建与回退

默认配置 `configs/fnnas/build.json` 的 `fnnas_analog_audio=true` 开启此步骤。`install_fnnas_audio.sh` 通过目标rootfs的apt/dpkg安装alsa-utils及依赖，离线构建时临时挂载/proc与/dev、禁止启动服务，结束时恢复DNS与policy-rc.d。不是只解包工具而不登记软件包。

```powershell
.\Build-FnNAS.ps1 -Version v13_fnos0701_audio_native_storage_r2 -Config configs/fnnas/build.json
```

成品在 `output/fnnas`，目标DTS归档在 `dts/fnnas`。Ubuntu稳定构建和Armbian不修改。

实机原DTB备份：`/boot/honghe-recovery/before-analog-audio/board.dtb`；本地备份：`backup/live-before-fnnas-audio.dtb`。需要回退时将备份恢复到 `/boot/dtb/rockchip/rk3588-honghe-e088.dtb` 后重启。音频修正已经在线验收，新整镜像仍需独立刷机首启验证。

## SATA布局变更

本轮用户确认已在飞牛界面初始化SATA存储池。盘现为MD RAID/LVM/Btrfs，由飞牛挂到 `/vol1`；此前裸ext4 UUID已不存在。移除旧的 `/data` ext4 fstab行，原fstab备份为 `/etc/fstab.before-native-storage`。没有重新分区、格式化、改动存储池或给/data创建指向/vol1的别名。

默认配置 `data_uuid` 置空，后续镜像不绑定某台设备过去的SATA UUID，由飞牛管理数据盘。v12及历史排查配置保留原状用于追溯，不能把其/data自动挂载设置当作当前存储池布局。

## 证据

- `log/validation/fnnas-audio-after-reboot.txt`：声卡、驱动绑定及首次时钟诊断。
- `log/validation/fnnas-audio-clock-playback.txt`：准确MCLK与48kHz播放退出0。
- `log/validation/fnnas-audio-mixer-restore.txt`：音量恢复成功；该次检查随后因旧/data不存在退出1，音频服务本身退出0。
- `log/validation/fnnas-native-storage-and-audio.txt`：确认/vol1已挂载，音频服务和保存音量正常。


成品：`fnnas_honghe_rk3588_dhcp_v13_fnos0701_audio_native_storage_r2.img`，3859808256字节。SHA256：`d8ac627571d362f8743d26e15166f6321035f945675f99e0bd3f2663a0c39f9e`。构建验证、Btrfs只读元数据检查、ext4检查、引导区读回、本地主备GPT与下载后完整摘要校验通过。当前实机音频已在线验收；该新整镜像尚待刷机首启测试。

未初始化硬盘与完整构建步骤见 [构建原理](FnNAS-build-principles.md)，完整问题索引见 [排查手册](FnNAS-porting-troubleshooting.md)。

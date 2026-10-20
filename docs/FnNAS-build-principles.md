# 鸿合 E088 fnOS 镜像：构建方法与工作原理

本说明对应2026-10-20的FnNAS独立流水线，以及 `v13_fnos0701_audio_native_storage_r2`。实机修正已分别验收，完整成品仍需重新刷机首启验收。问题与证据见 [排查手册](FnNAS-porting-troubleshooting.md)。

## 1. 本工程实际构建什么

当前流程是“基础整盘镜像重封装 + 目标内核原生DTB的板级适配 + 用户态配置安装”。它复用飞牛0701基础镜像中的ARM64内核、模块、固件和Debian 12/飞牛用户态，不会每次从源码重新编译Linux，也不会从零编译飞牛闭源服务。

基础镜像：`fnos_Mainland-PE_arm_1.2.0701_orangepi-5-plus_2882.img`；配套内核：`6.18.18.c1145-trim`。当前代码不能自动将任意新飞牛版本变成本板稳定镜像；基础版本改变后，要重新检查分区、内核配置、模块、原生DTB路径与绑定。

Ubuntu稳定版使用6.1.99体系，Armbian使用其独立配套内核。虽然都是RK3588，设备树内的CRU时钟编号、复位编号、PHY参数数量、图连接及驱动接口可能不同。把Ubuntu的完整DTB复制到FnNAS并不能保证正确。这里从目标DTB起步，只移植确认过的GPIO、pinmux、供电/总线位置与物理连接。

## 2. 从上电到NAS服务的路径

```mermaid
flowchart TD
    A[RK3588 BootROM] --> B[原厂DDR初始化与SPL]
    B --> C[原厂BL31 / OP-TEE / U-Boot]
    C --> D[boot.scr 或 extlinux.conf]
    D --> E[配套内核 + 鸿合适配DTB]
    E --> F[板载eMMC Btrfs根分区]
    F --> G[systemd / udev / 板级初始化]
    G --> H[PCIe网卡 / bond0 DHCP / IP显示]
    G --> I[飞牛Web与存储池管理]
    G --> J[风扇 / 音频 / GPU用户态]
```

0701 c1145基础镜像没有initramfs，因此内核必须自己识别eMMC并挂载Btrfs。旧版本带initramfs时，早期用户态可以加载模块、解析根UUID；这个条件不能跨版本假设存在。

CPU、显示、网络和音频也不是一条串行日志链：udev并发加载模块，所以最后一条可见日志不一定对应实际阻塞者。独立心跳与实际网络/设备证据用于区分控制台输出停止、用户态等待和内核异常。

## 3. 分区和原厂引导为什么都要保留

v13镜像大小为3859808256字节。分区表如下，单位为512字节LBA，不是RAM地址：

| 部分 | 位置/格式 | 用途 |
| --- | --- | --- |
| GPT主表与引导保留区 | 盘头；首分区从LBA65536开始，即32MiB | 保留Rockchip原厂引导布局 |
| p1 | LBA65536–843775，ext4，约380MiB | /boot，包含内核、DTB及启动脚本 |
| p2 | LBA876544–7522303，Btrfs | 系统根分区；实机首启可能扩容 |
| 备份GPT | 镜像末尾 | 分区表副本及CRC |

原厂引导材料来自工程 `backup` 中的 `gpt_loader_16M.img`、`uboot.img`、`trust.img`。脚本写回的是选定引导数据区间，而不是把旧整份GPT覆盖到新镜像：

- Loader区：从LBA64开始，取原厂备份到LBA16384之前的数据。
- U-Boot：写到LBA16384（8MiB）。
- Trust：写到LBA24576（12MiB）。

每段写入前检查不跨入第一个文件系统分区，写入后逐字节读回。保留原厂DDR/SPL/Trust/U-Boot减少早期启动兼容性变化；但保留bootloader并不证明目标Linux驱动配置已经正确。替换Loader或ATF属于另一项独立工程。

## 4. 一键入口与隔离边界

| 文件/目录 | 作用 |
| --- | --- |
| Build-FnNAS.ps1 | Windows入口，转发版本、配置、下载选项 |
| builds/fnnas/src/onekey_build.py | SSH上传、缓存校验、远端构建、下载与摘要核对 |
| configs/fnnas/build.json | 当前正常配置；不包含密码 |
| builds/fnnas/src/build_ip105_images.sh | 操作新的镜像文件，适配DTB、安装服务、恢复引导、运行校验 |
| builds/fnnas/src/adapt_honghe_dtb.py | 主板总线、供电、网卡、USB、风扇等基础适配 |
| builds/fnnas/src/adapt_fnnas_audio.py | mainline音频绑定及原厂接线的单独适配 |
| builds/fnnas/src/install_fnnas_audio.sh | 用目标rootfs的apt/dpkg安装ALSA工具与初始化服务 |
| builds/fnnas/src/install_fnnas_mali.sh | 校验并私有安装经实测的Mali用户态 |
| builds/fnnas/src/verify_ip105_images.sh | 只读检查分区文件系统、启动参数、DTB和服务 |
| builds/fnnas/src/verify_gpt.py | Windows端读取主备GPT、CRC、分区边界和两表一致性 |

FnNAS配置必须含 `pipeline=fnnas-experimental`。入口拒绝其他流水线配置；shell入口只接受fnnas。Ubuntu资产位于 `builds/ubuntu/src`，其14个冻结文件按stable-lock.json核对；Armbian使用 `builds/armbian/src`。当前提交没有修改这两条流水线。

远端每次运行使用 `project/fnnas-experimental/runs/<version>/assets` 的独立资产快照，版本只能含字母、数字、下划线、连字符，已有版本目录会拒绝重建。不要编辑正在构建的assets或复用同一个版本覆盖镜像。远端维护副本source不等于某次不可变构建快照。

## 5. 构建准备与执行

验证过的构建服务器是192.168.1.109，工作数据在 `/data/disk_sea/logcode/honghe_rk3588`，配置中记录完整基础镜像与备份路径。迁移服务器时先编辑FnNAS独立配置，不更改Ubuntu稳定配置。

Windows需要Python 3.11或以上（脚本使用hashlib.file_digest）及requirements.txt中的Paramiko。当前已用Python 3.14执行过。服务器需要Python3、loop/mount工具、gdisk/sfdisk、dtc/fdtget/fdtput、U-Boot mkimage/dumpimage、Btrfs和ext4工具、systemd-analyze、curl等；旧initramfs诊断另需unmkinitramfs/cpio/gzip。

音频安装会在ARM64 rootfs内运行apt/dpkg。在本项目x86_64服务器上，已配置qemu-aarch64与binfmt解释器；若换机器，应先确认能在目标rootfs内执行ARM64程序，不能因有Python就假设chroot可执行异构ELF。该步骤需要能访问基础rootfs配置的Debian软件源。

```powershell
python -m pip install -r requirements.txt
.\Build-FnNAS.ps1 -Version my_fnos_0701_01 -Config configs/fnnas/build.json
```

版本名使用新值。密码交互输入或通过当前进程的HONGHE_SSH_PASSWORD提供，不写进JSON、脚本、文档或Git。PowerShell入口会要求Python在PATH中；也可直接用已安装解释器运行：

```powershell
C:\Python314\python.exe builds/fnnas/src/onekey_build.py `
  --version my_fnos_0701_01 --config configs/fnnas/build.json
```

只取回已经成功构建的同一版本：

```powershell
.\Build-FnNAS.ps1 -Version my_fnos_0701_01 -FetchOnly
# 只在服务器构建，暂不下载
.\Build-FnNAS.ps1 -Version my_fnos_0701_02 -NoDownload
# 低带宽场景显式选择gzip传输；本地千兆环境默认raw更快
.\Build-FnNAS.ps1 -Version my_fnos_0701_01 -FetchOnly -Transfer gzip
```

这里的构建命令不烧写eMMC。刷机是之后单独操作，必须确认目标介质；不要把SATA数据盘当作系统烧录目标。

## 6. 脚本内部每一步做了什么

1. **固定输入。** 上传LF格式的脚本、配置到新版本目录；校验或下载固定SHA256的Mali包到缓存。不同运行保留各自快照。
2. **复制基础镜像。** 对新的目标文件使用reflink/sparse复制；重新生成GPT GUID和根Btrfs、启动ext4文件系统UUID，避免克隆标识重复。原始基础镜像不改动。
3. **用loop暴露分区。** 挂载新镜像的p1/p2到私有临时工作目录；所有文件系统修改发生在新镜像，不在实机SATA上。
4. **保留目标内核配套。** 自动确定内核文件和initrd是否存在，保留相同release的模块/固件，读取该基础镜像自己的orangepi DTB进行适配。
5. **迁移板级接线。** 将CPU buck迁至I2C6、修复PCIe/GMAC冲突、恢复SATA和三口USB3上游，保留目标时钟/复位/PHY绑定；主备网口采用r8169。设备status开启后仍需实测。
6. **安装音频。** 追加I2C3:0x10 codec、I2S0和simple-audio-card。chroot安装alsa-utils前禁用服务启动，临时处理DNS、/proc和/dev；退出后恢复。预先准备离线rootfs缺失的易失/var/log路径并关闭dpkg伪终端，防止安装过程因日志目录不存在失败。
7. **安装私有Mali运行库。** 仅解包固定摘要ARM64 deb，不执行维护脚本；放在/opt/honghe/libmali，用OpenCL ICD和显式GLES wrapper，不替换系统Mesa，不提供虚假的Vulkan ICD。版权文件随库保存。
8. **安装系统服务。** bond0采用active-backup和DHCP；屏幕/登录信息显示当前地址。周期风扇兼容标准cooling-maps，内核温控保留；关闭供体pwm-fancontrol。音频初始化最多等待20秒找声卡，并保存/恢复用户音量。
9. **生成根定位和启动文件。** 根据新UUID重写根与/boot的fstab；无initramfs时校验内建MMC/Btrfs和mmc0别名，bootargs使用/dev/mmcblk0p2。boot.cmd/boot.scr与extlinux.conf保持相同内核、DTB和参数。
10. **去掉供体初始化。** board.json只描述本板且不执行供体GPIO数组；保留原rc.local备份。正常配置屏蔽Plymouth，不安装诊断心跳，不携带initcall_debug刷屏参数。
11. **可选数据盘挂载。** data_uuid非空才写入/data ext4挂载。当前默认空，数据盘由飞牛管理；没有自动分区、格式化或导入存储池步骤。
12. **落盘与恢复引导。** 同步并卸载后写回指定原厂引导段，读回验证，再进入只读校验。保存DTS/DTB、目标内核配置和软件包清单。
13. **生成交付清单。** 成功后写build-<version>.json、SHA256SUMS.<version>，记录输入脚本、配置、基础镜像、备份及Mali包摘要。
14. **原始传输与本地校验。** 用SSH原始数据流下载至.part；检查远端退出状态、准确长度、完整SHA256，成功后才重命名成.img。入口最后下载DTS归档，本地GPT检查另行手动执行。

注意：一键Python流程完成完整镜像SHA256下载校验；`verify_gpt.py` 是独立本地检查命令，当前不会被Python入口自动调用。项目交付时已手动执行并保存报告，不能把独立工具描述成自动步骤。

## 7. 未初始化硬盘为什么不阻止启动

系统根分区在板载eMMC。v13 r2镜像fstab已只读核对为根Btrfs、/boot ext4、/tmp tmpfs，`data_uuid`为空，没有SATA UUID依赖。因此设计上允许空盘/未初始化盘，系统启动后由飞牛网页进行存储配置；这个场景尚未单独实机启动测试。

历史裸ext4曾挂/data。用户在飞牛初始化后，盘变为MD/LVM/Btrfs并由飞牛挂/vol1，旧ext4 UUID消失；本轮确认后删除旧fstab行，不改动现有存储池。不要把过去的/data UUID写进所有新镜像，也不要假设任意/dev/sda都是同一块SATA盘。

无initramfs时的固定root路径只对已经验证mmc0别名的本板eMMC布局成立。换SD、NVMe或新内核枚举规则，需要重新设计根定位，不应直接照搬。

## 8. 校验通过到底说明什么

| 校验 | 能证明 | 不能证明 |
| --- | --- | --- |
| 输入/输出SHA256 | 某次输入与成品字节可核对、传输未损坏 | 硬件驱动正确 |
| 主备GPT CRC与边界 | 分区表结构自洽，两表一致，范围在镜像内 | 上板一定可启动 |
| ext4 e2fsck -fn | /boot文件系统离线检查结果 | 目标eMMC物理可靠性 |
| btrfs check --readonly | 根分区元数据检查 | 全部文件数据扇区都已验证 |
| DTB/服务/脚本检查 | 指定节点/引用和配置存在、语法与依赖可解析 | USB协商速率、耳机出声、NPU推理 |
| 原厂引导区读回 | 镜像引导数据与备份相同 | DDR/ATF在全部硬件版本均兼容 |
| 实机有限功能测试 | 对应测试条件下功能通过 | 长时稳定性、所有接口和全新整镜像首启 |

```powershell
C:\Python314\python.exe builds/fnnas/src/verify_gpt.py `
  output/fnnas/fnnas_honghe_rk3588_dhcp_v13_fnos0701_audio_native_storage_r2.img
Get-FileHash -Algorithm SHA256 output/fnnas/fnnas_honghe_rk3588_dhcp_v13_fnos0701_audio_native_storage_r2.img
```

看到.img文件并不代表成功。失败的构建可能留下中间镜像，只有IMAGE_VERIFY_SUCCESS、BUILD_IP105_SUCCESS和对应清单/摘要都完成，才进入下载交付。保留失败日志，清理自己生成的失败产物时精确指定路径，不删除基础镜像和原厂备份。

## 9. 速度、复现与版本升级

本地千兆实测，约3.86GB镜像原始SSH传输33.56秒、115.0MB/s；这是十进制MB/s，SHA256另约2.61秒。压缩/解压在当前CPU条件下比传输节省的时间更多，默认raw；其他链路要重新测量。不要用U盘约9.45MB/s的短读结果代表USB3总线性能。

每次生成随机UUID/GUID，并可能获取软件源当前的软件包，所以不承诺逐字节可重复构建。build清单用于追踪此次输入；需要严格复现时，还须固定基础镜像摘要、deb版本/包缓存、所有脚本与构建环境。缓存中的Mali包已经按摘要固定。

升级飞牛基础镜像时，先复制配置到新的实验配置/版本，检查release、initramfs、DTB节点、内建根存储驱动及模块；通过离线检查后，再验收首启、网页初始化后重启、两口DHCP切换、SATA、USB、风扇、CPU、GPU和音频。NPU、OTG、HDMI输入与热重启USB回落仍按待验收项处理。不得将新实验配置覆盖Ubuntu冻结资产。

## 10. 产物在哪里

- 本地镜像/日志/清单：output/fnnas；Git默认忽略大镜像与原始日志。
- 版本DTS/DTB/内核配置/包清单：dts/fnnas；可用于diff和回溯。Git显式保存交付版快照，普通中间构建快照留在本地；已有受跟踪的历史快照保留。
- 远端不可变运行资产：配置remote_project下的runs/<version>/assets。
- 远端成品与清单：配置output_dir。
- 本地公开验收摘要：[releases/fnnas-v13-validation.json](releases/fnnas-v13-validation.json)。

当前成品SHA256：`d8ac627571d362f8743d26e15166f6321035f945675f99e0bd3f2663a0c39f9e`。实际交付以同名版本的SHA256SUMS为准。此镜像包含飞牛原有软件及第三方组件，分发时应分别遵守来源条款；构建代码本身不替代软件分发授权。

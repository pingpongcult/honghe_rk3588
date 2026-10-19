# 鸿合 (HongHe) RK3588 录播/OPS设备 完整探测、安卓备份与 FNOS 构建适配报告

> **设备 IP**: `192.168.1.6:5555` (ADB Root已就绪)  
> **构建主机**: `192.168.1.109` (`yan@192.168.1.109`, 路径: `/data/disk_sea/logcode/fnnas`)  
> **测试与备份日期**: 2026-10-07  

---

## 目录
1. [设备基本信息与硬件探测全景](#1-设备基本信息与硬件探测全景)
2. [外设拓扑与关键芯片详解](#2-外设拓扑与关键芯片详解)
3. [Android 镜像备份全记录](#3-android-镜像备份全记录)
4. [DTS 设备树提取与反编译](#4-dts-设备树提取与反编译)
5. [未来构建 FNOS (飞牛NAS) 镜像完整方案](#5-未来构建-fnos-飞牛nas-镜像完整方案)
6. [灾难恢复与刷机还原指南](#6-灾难恢复与刷机还原指南)

---

## 1. 设备基本信息与硬件探测全景

### 1.1 系统与板型规格
* **主控 SOC**: Rockchip RK3588 (4× Cortex-A76 @ 2.4GHz + 4× Cortex-A55 @ 1.8GHz)
* **GPU**: ARM Mali-G610 MC4
* **NPU**: 6.0 TOPS 独立神经网络处理器
* **板卡代号 / Model**: `rk3588_e088` (鸿合定制教育/录播硬件平台)
* **原厂系统**: Android 12 (Kernel `5.10.110-abV1.0.3 #51 SMP PREEMPT`, 构建者 `jenkins@hht`)
* **运行内存 (RAM)**: **8 GB** LPDDR4x (`MemTotal: 7,848,124 kB`)
* **板载存储 (eMMC)**: **16 GB** eMMC 5.1 (`/dev/block/mmcblk0`, 共 15,267,840 blocks)
* **扩展硬盘 (SATA)**: **1 TB 2.5寸机械/固态硬盘** (`/dev/block/sda`, 型号 `ST1000LM048-2E7172`, 协商速率 SATA 3.0 6.0 Gbps 全速)

### 1.2 存储分区全映射表 (`/dev/block/by-name/`)
| 分区名 | 块设备节点 | 大小 (KB) | 容量 | 用途说明 |
| :--- | :--- | :--- | :--- | :--- |
| **gpt_loader** | `/dev/block/mmcblk0` (前16MB) | 16,384 | 16 MB | GPT分区表、IDBLoader (DDR初始化 + Miniloader) |
| **mmcblk0boot0** | `/dev/block/mmcblk0boot0` | 4,096 | 4 MB | eMMC Boot0 引导备份块 |
| **mmcblk0boot1** | `/dev/block/mmcblk0boot1` | 4,096 | 4 MB | eMMC Boot1 引导备份块 |
| **security** | `mmcblk0p1` | 4,096 | 4 MB | 安全密钥与加密元数据 |
| **uboot** | `mmcblk0p2` | 4,096 | 4 MB | U-Boot 引导加载程序 |
| **trust** | `mmcblk0p3` | 4,096 | 4 MB | ATF (ARM Trusted Firmware) / OP-TEE |
| **misc** | `mmcblk0p4` | 4,096 | 4 MB | 启动模式与Recovery命令控制参数 |
| **dtbo** | `mmcblk0p5` | 4,096 | 4 MB | 设备树覆盖层 (Device Tree Blob Overlay) |
| **vbmeta** | `mmcblk0p6` | 1,024 | 1 MB | Android 校验引导元数据 (AVB 2.0) |
| **boot** | `mmcblk0p7` | 40,960 | 40 MB | Android 内核内核镜像 (Kernel Image + ramdisk + resource) |
| **recovery** | `mmcblk0p8` | 110,592 | 108 MB | 原厂恢复系统镜像 |
| **backup** | `mmcblk0p9` | 380,928 | 372 MB | 出厂预留备份分区 |
| **cache** | `mmcblk0p10` | 393,216 | 384 MB | 缓存临时分区 |
| **metadata** | `mmcblk0p11` | 16,384 | 16 MB | 动态分区元数据 |
| **super** | `mmcblk0p12` | 3,186,688 | ~3.04 GB | 动态物理超分区 (内含 system, vendor, odm, product) |
| **userdata** | `mmcblk0p13` | 11,113,440 | ~10.60 GB | 用户数据分区 (挂载在 `/data`) |

---

## 2. 外设拓扑与关键芯片详解

```mermaid
flowchart TD
    subgraph RK3588["Rockchip RK3588 SOC"]
        GMAC0["GMAC0 (RGMII)"]
        PCIE_V3["PCIe 3.0 Controller (fe160000)"]
        PCIE_V2["PCIe 2.0 Controller (fe190000)"]
        SATA2["SATA Controller 2 (fe220000)"]
        I2C4["I2C-4 Bus"]
        I2C1["I2C-1 / I2C-2 Bus"]
        PWM1["PWM-1 Channel (febe0010)"]
        HDMI_TX0["HDMI 2.1 TX (fde80000)"]
        MIPI_CSI["MIPI CSI-2 Host (csi2-dphy0)"]
    end

    GMAC0 --> |RGMII-RXID| RTL8211F["Realtek RTL8211F PHY (eth0 千兆网口)"]
    PCIE_V3 --> |x1 / x2 PCIe| RTL8111_1["Realtek RTL8111H PCIe (poe1 POE千兆口)"]
    PCIE_V2 --> |x1 PCIe| RTL8111_2["Realtek RTL8111H PCIe (poe2 POE千兆口 当前连接)"]
    SATA2 --> |SATA 6.0Gbps| HDD["1TB 2.5寸 SATA 硬盘 (/dev/sda)"]
    PWM1 --> FAN["4-Pin 智能调速散热风扇 (pwm-fan, hwmon4)"]
    I2C1 --> ES8316["Everest ES8336/ES8316 音频编解码 Codec"]
    I2C4 --> LT6911["龙迅 LT6911UXC HDMI-to-MIPI 接收芯片"]
    LT6911 --> |4-Lane MIPI| MIPI_CSI
    HDMI_TX0 --> HDMI_OUT["HDMI 2.1 4K/8K 视频输出"]
```

### 2.1 网络子系统 (3个千兆以太网口)
1. **`eth0` (普通千兆口)**:
   - 控制器: RK3588 内置 `rk_gmac-dwmac` (物理地址 `fe1b0000.ethernet`)
   - PHY 芯片: **Realtek RTL8211F** (挂载在 GMAC0 MDIO 总线地址 `0x01`，工作模式 `rgmii-rxid`)
2. **`poe1` (支持 802.3af POE 千兆口 1)**:
   - 控制器: **Realtek RTL8111H** (PCI 设备 ID `10ec:8168`, 总线 `01:00.0`)
   - 挂载总线: RK3588 PCIe 3.0 控制器 (`pcie@fe160000`, 2-lane 模式)
3. **`poe2` (支持 802.3af POE 千兆口 2, 当前连接口)**:
   - 控制器: **Realtek RTL8111H** (PCI 设备 ID `10ec:8168`, 总线 `11:00.0`)
   - 挂载总线: RK3588 PCIe 2.0 控制器 (`pcie@fe190000`, 1-lane 模式)
   - 当前 IP: `192.168.1.6/24`

### 2.2 存储与 SATA 控制器
- **SATA 控制器节点**: `sata@fe220000` (兼容 `rockchip,rk-ahci`, `snps,dw-ahci`)
- **PHY 绑定**: `phys = <&combphy0_ps 1>`
- **当前接入设备**: 1TB 2.5寸 SATA 机械硬盘 (`ST1000LM048-2E7172`)，协商速率 **SATA 3.0 6.0 Gbps**，工作正常。

### 2.3 音频子系统 (Everest ES8336 / ES8316)
- **声卡节点**: `es8316-sound` (驱动兼容 `rockchip,multicodecs-card`)
- **DAC/ADC Codec**: Everest ES8336 挂载在 I2C 总线，由内核 `es8316` 驱动驱动，支持 3.5mm 耳机输出、立体声扬声器回放以及模拟麦克风输入录音。

### 2.4 视频输入与 HDMI-IN (LT6911UXC)
- **桥接芯片**: 龙迅 **Lontium LT6911UXC** (HDMI 1.4 转 4-Lane MIPI CSI-2 接收器)
- **I2C 控制通道**: I2C-4，从机地址 `0x2b` (`lt6911uxc@2b`)
- **MIPI 捕获通道**: 绑定至 RK3588 `csi2-dphy0` 与 `rkisp` Unite 视频捕获驱动。

### 2.5 散热与智能调速风扇
- **设备类型**: `pwm-fan` (内核 `hwmon4`)
- **PWM 通道**: RK3588 `pwm1` 节点 (`0xfebe0010`)，周期 `50,000 ns` (20 kHz)
- **温控挡位与策略**:
  - `<40°C`: 挡位 0 (转速 0%)
  - `40°C`: 挡位 1 (PWM 80/255, 约 31%)
  - `60°C`: 挡位 2 (PWM 100/255, 约 39%)
  - `65°C`: 挡位 3 (PWM 140/255, 约 55%)
  - `70°C`: 挡位 4 (PWM 200/255, 约 78%)
  - `80°C`: 挡位 5 (PWM 255/255, 100% 全速)
- **供电总开关**: `jw_io_control` (GPIO `fan_power`)

---

## 3. Android 镜像备份全记录

针对设备上宝贵的 1TB SATA 硬盘及千兆网络，采取了**全盘底层无损镜像 + 关键分区独立备份**双重方案。

### 3.1 备份文件清单与存放位置
1. **设备端 SATA 硬盘物理存放路径**: `/data/sata/android_backup/`
   - `mmcblk0_full.raw` (14.56 GB / 15,634,268,160 字节): **16GB eMMC 绝对完整全盘物理镜像**。
   - `partitions/gpt_loader_16M.img` (16 MB): 包含 GPT 分区表与 Miniloader/IDBLoader。
   - `partitions/mmcblk0boot0.img` (4 MB) & `partitions/mmcblk0boot1.img` (4 MB)
   - `partitions/boot.img` (40 MB): 原厂 Android 内核引导镜像。
   - `partitions/uboot.img` (4 MB): 原厂 U-Boot。
   - `partitions/trust.img` (4 MB): ARM Trusted Firmware 安全固件。
   - `partitions/dtbo.img` (4 MB): 设备树覆盖镜像。
   - `partitions/misc.img` (4 MB): 启动控制参数镜像。
   - `partitions/vbmeta.img` (1 MB): AVB 签名校验镜像。
   - `partitions/recovery.img` (108 MB): 原厂 Recovery 镜像。
   - `partitions/super.img` (3.04 GB): Android 动态系统镜像。
   - `partitions_md5.txt`: 各分区 MD5 校验文件。

2. **本地电脑同步备份目录**: `E:\logcode\honghe_rk3588\backup\`
   - 已同步所有关键引导分区镜像 (`boot.img`, `dtbo.img`, `uboot.img`, `trust.img`, `gpt_loader_16M.img` 等)。

3. **远程编译主机同步备份目录**: `192.168.1.109:/data/disk_sea/logcode/honghe_rk3588/backup/`
   - 已双向备份同步，防止任何单点故障。

---

## 4. DTS 设备树提取与反编译

### 4.1 提取与反编译流程
1. 直接从运行中的设备 live Linux 内核虚拟文件系统中提取设备树二进制文件：
   ```bash
   adb shell "cat /sys/firmware/fdt" > fdt.dtb
   ```
2. 上传至远程 Linux 构建机使用官方 `dtc` 工具精准反编译：
   ```bash
   dtc -I dtb -O dts -o honghe_rk3588_live.dts fdt.dtb
   ```
3. 生成的完整反编译 DTS 文件已保存在：
   - 本地: `E:\logcode\honghe_rk3588\probe_info\honghe_rk3588_live.dts`
   - 远程编译机: `/data/disk_sea/logcode/honghe_rk3588/dts/honghe_rk3588_live.dts`

---

## 5. 未来构建 FNOS (飞牛NAS) 镜像完整方案

参考开源项目 [ophub/fnnas](https://github.com/ophub/fnnas)，构建机（`192.168.1.109`）上的代码已准备好，其构建流程高度标准化：

### 5.1 适配原理
`ophub/fnnas` 基于 Debian/Ubuntu 根文件系统，并配合定制的 Rockchip 6.1 内核 (`kernel-rockchip-6.1.*`)。
在 `fnnas` 构建体系中：
1. 依赖 `/etc/model_database.conf` 识别设备并绑定设备树。
2. 设备编译脚本 `./renas -b <board_name>` 根据代号读取 DTS，生成专用 bootfs / rootfs，并打包为 `.img.xz`。

### 5.2 向 FNOS 添加鸿合 RK3588 板型支持的步骤
在远程主机 `192.168.1.109` 上的 `/data/disk_sea/logcode/fnnas` 目录下：

1. **添加设备记录到数据库**:
   编辑 `make-fnnas/fnnas-files/common-files/etc/model_database.conf`，在 RK3588 区域（例如 r128 之后）添加：
   ```text
   r129    :HongHe-RK3588                                 :rk3588   :rk3588-honghe-e088.dtb                   :NA                           :u-boot.itb                          :idbloader.img                   :8GB-RAM,16GB-eMMC,1TB-SATA,3x1Gb-Nic,POE   :rockchip/all          :rockchip    :rk3588       :armbianEnv.txt  :yan                                                  :honghe-rk3588             :yes
   ```

2. **编译并放入 DTB**:
   将反编译提取的 DTS 编译为二进制：
   ```bash
   dtc -I dts -O dtb -o rk3588-honghe-e088.dtb honghe_rk3588_live.dts
   ```
   放入对应内核的 `dtb/rockchip/` 目录下。

3. **运行打包命令**:
   ```bash
   cd /data/disk_sea/logcode/fnnas
   sudo ./renas -b honghe-rk3588
   ```
   构建完成后将在 output 目录下生成 `fnnas_rockchip_honghe-rk3588_*.img`。

---

## 6. 灾难恢复与刷机还原指南

如果设备系统出现异常或需要恢复原厂 Android：
1. **通过原盘恢复**:
   由于 SATA 硬盘 `/data/sata/android_backup/mmcblk0_full.raw` 完好保留，只要进入任何 Linux 环境（如 TF/U 盘启动的 Armbian 或 Maskrom Loader 模式）：
   ```bash
   dd if=/data/sata/android_backup/mmcblk0_full.raw of=/dev/mmcblk0 bs=4M status=progress
   ```
2. **通过 RKDevTool / Loader 模式刷回**:
   使用瑞芯微官方工具 `RKDevTool`，加载备份的 `uboot.img`、`boot.img`、`super.img` 等独立镜像，即可按分区选择刷回。

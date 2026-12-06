# 鸿合 (HongHe) RK3588 固件烧录、实战避坑与飞牛 (FNOS) 部署全指南

## 当前 E088 直刷流程

下载 [GitHub Releases](https://github.com/pingpongcult/honghe_rk3588/releases) 的 E088 镜像和 SHA-256。标为 `14910MiB` 的镜像解压后为 `15,634,268,160` 字节，适用于报告 `30,535,680` 个 512 字节扇区的三星 eMMC。整盘写入会覆盖 eMMC，先做全盘备份。遇到容量或板型差异，先到 QQ 群 **813788753** 核对。

1. 将 E088 进入 Maskrom，连接 OTG 和 CH340。Linux 主机用 `rkdeveloptool ld` 确认只连接一个目标，用 `rkdeveloptool db rk3588_spl_loader_v1.08.111.bin` 临时加载 [实测通信 Loader](firmware/e088/rk3588_spl_loader_v1.08.111.bin)。Windows RKDevTool 使用「高级功能 → Boot → 下载」临时加载；本次实机记录来自 Linux。
2. `rkdeveloptool rfi` 确认 eMMC 为 SAMSUNG、`30,535,680` 扇区。核对解压后的 `.img` SHA-256，然后用 `rkdeveloptool wl 0 RELEASE.img` 写入。RKDevTool 下载镜像页只选完整 `.img`，LBA 填 `0x00000000`，Loader 写入行保持不勾选。
3. Linux 下可用 `rkdeveloptool rl 0 30535680 readback.img` 回读整盘并比较 SHA-256。随后拔掉 OTG、断电重上电，从串口确认 `boot.scr`、内核和 DHCP。从日志显示的地址访问飞牛网页。首次启动会生成本机机器 ID，SSH 启动时生成本机主机密钥。

`e088-fnnas-ram-loader.bin` 是盘上已有 v13 r2 时的临时启动包。通信、直刷和 RAM 应急启动的文件清单见 [E088 Loader](firmware/e088/README.md)。以下为历史烧录记录。

> **2026-12-06 E088 冷启动记录**。飞牛 v13 r2 停在 SPL 时，使用 [E088 定点恢复与回读流程](docs/FnNAS-porting-troubleshooting.md#2026-12-06e088-冷启动停在-spl)。完整 raw 镜像、Maskrom 临时 Loader、FIT `uboot.img` 和 Android `boot.img` 分别对应不同操作。Android `boot.img` 曾误写到 `0x4000` 并跨过 `Trust`、覆盖飞牛 `BOOT`。原厂分区还原表仅适用于已核对的原厂 Android GPT。

> **2026-10-11 更新**：最新 v16 镜像使用 DHCP，地址显示于 HDMI 屏幕和调试串口；当前实机为 `192.168.1.7/24`，不能继续假定固定 `.105`。最新完整镜像保存到 `C:\Users\ADMIN\honghe_images\`，文件名含 `dhcp_v16_dhcp`；以下旧镜像路径为历史记录。FnNAS v16 离线校验通过，尚未烧录验证实机启动和 NAS 服务；Ubuntu 音视频实测结果不能直接代表 FnNAS。完整镜像写入会替换 eMMC 系统，保留现有备份。

> **配套工具路径**: `E:\硬件开发\RK3588\windows\RKDevTool_Release_v2.92\RKDevTool.exe`  
> **固件与引导文件**: `E:\logcode\honghe_rk3588\fnnas_honghe_rk3588_emmc_direct.img` & `MiniLoaderAll.bin`  
> **备份文件存储**: 本地 `E:\logcode\honghe_rk3588\backup\` 与 设备内置SATA硬盘 `/data/sata/android_backup/`  
> **脚本工具库**: `E:\logcode\honghe_rk3588\scripts\`  

---

## 目录
1. [烧录实战踩坑与核心避坑指南 (必读)](#1-烧录实战踩坑与核心避坑指南-必读)
   - [1.1 误用 `reboot bootloader` 卡开机 Logo 且工具不识别](#11-误用-reboot-bootloader-卡开机-logo-且工具不识别)
   - [1.2 报错「创建IMAGE对象失败,停止执行!」](#12-报错创建image对象失败停止执行)
   - [1.3 报错「IDB将会被system破坏,不要写数据在4780扇区之前」](#13-报错idb将会被system破坏不要写数据在4780扇区之前)
2. [飞牛 NAS (FNOS) 单文件 eMMC 直刷极简流程](#2-飞牛-nas-fnos-单文件-emmc-直刷极简流程)
3. [设备进入 LOADER 刷机模式的正确方法](#3-设备进入-loader-刷机模式的正确方法)
4. [Android 原厂系统分区还原与全量回滚](#4-android-原厂系统分区还原与全量回滚)
5. [备份镜像完整性与分区映射表](#5-备份镜像完整性与分区映射表)
6. [极端变砖与 Maskrom 底层救砖](#6-极端变砖与-maskrom-底层救砖)

---

## 1. 烧录实战踩坑与核心避坑指南 (必读)

在瑞芯微 RK3588 平台的实际 Windows 刷机过程中，常遇到以下三大典型问题。以下为底层原因剖析与经实测验证的终极解决方案：

```
                             [ 常见刷机问题拓扑 ]
                                      │
     ┌────────────────────────────────┼────────────────────────────────┐
     ▼                                ▼                                ▼
【卡开机 Logo 且找不到设备】      【创建IMAGE对象失败】        【IDB将会被system破坏】
模式混淆: Fastboot ≠ Loader     路径选错目录 / 缺少Loader     全盘0x0写入触发IDB写保护
  (解法: adb reboot loader)        (解法: 填入MiniLoader)        (解法: 第1行取消打勾)
```

### 1.1 误用 `reboot bootloader` 卡开机 Logo 且工具不识别

#### 常见现象
在终端执行了 `adb -s <IP>:5555 reboot bootloader` 后，显示屏一直停留在鸿合/Android 开机 Logo 画面不动；同时打开 `RKDevTool.exe`，底部始终显示 **“没有发现设备”**。

#### 深度原因
1. **通信协议完全不同**：
   - 执行 `reboot bootloader` 会使设备按照 Google Android 原生规范进入 **Fastboot 模式**（USB VID 为 `0x18D1`，PID 为 `0xD00D`）；
   - `RKDevTool.exe` 走的是瑞芯微专有的 **Rockusb 通信协议**（USB VID 为 `0x2207`，PID 为 `0x350A`）。在 Fastboot 状态下，RKDevTool 无法与设备握手，因此显示“没有发现设备”。
2. **物理数据线连接必选**：
   - RKDevTool **无法通过局域网/网线刷机**。必须使用 USB 数据线将电脑的 USB 端口连接至设备前面板标有 **OTG** 的接口。

#### 解决与脱困方法
- **脱困恢复正常开机**：
  - 拔掉 DC 电源插头，等待 3 秒后重新插上电源开机；或者在电脑终端执行：
    ```powershell
    fastboot reboot
    ```
- **正确切换至 RKDevTool 识别的模式**：
  - 设备开机进入 Android 后，执行正确的 Rockchip 专有命令（**末尾千万不要带 boot**）：
    ```powershell
    adb connect 192.168.1.6:5555
    adb -s 192.168.1.6:5555 reboot loader
    ```
  - 命令执行后，RKDevTool 底部将瞬间变为：`发现一个LOADER设备`。

---

### 1.2 报错「创建IMAGE对象失败,停止执行!」

#### 常见现象
在 RKDevTool 的“下载镜像”列表里选好了镜像，点击【执行】按钮，瞬间弹窗红叉报错：`创建IMAGE对象失败,停止执行!`。

#### 深度原因与日志诊断
查看 RKDevTool 的底层日志（`Log\LogYYYY-MM-DD.txt`）通常包含两类错误：
1. `Error:CheckDownloadItem-->... is not existed!`：
   - 用户在选择镜像时，误点中了解压后生成的**同名文件夹**（文件夹名以 `.img` 结尾）。Windows 底层 `CreateFile` 无法以只读文件句柄打开目录，导致对象构建失败。
2. `Error:Loading loader failed, err=-5`：
   - RKDevTool 在点击【执行】时，底层必须首先创建 Loader 通信句柄。如果列表第 1 行被重命名为其他名字（如 `system`）且没有指定有效的 `.bin` 文件，或者缺少 Loader 项，内部调用 `CLoader::CreateImageObject` 失败返回 `-5`。

#### 解决方案
1. 列表第 1 行的名字必须保持为 **`Loader`**；
2. 路径指定为有效的引导文件：`E:\logcode\honghe_rk3588\MiniLoaderAll.bin`；
3. 确保第 2 行镜像路径指向的是真实存在的 `.img` 文件，而不是文件夹。

---

### 1.3 报错「IDB将会被system破坏,不要写数据在4780扇区之前」

#### 常见现象
右侧日志显示已经成功完成了以下步骤：
```text
测试设备成功
校验芯片成功
获取FlashInfo成功
准备IDB成功
下载IDB成功
等待Loader成功
```
但随后突然打印红字并终止：
```text
IDB将会被system破坏,不要写数据在4780扇区之前
下载失败
```

#### 深度原因
- RKDevTool 具有内部闪存写保护逻辑。当第一行勾选了 `Loader` 时，工具会先执行 `DownloadIDB`，把 Loader 烧写入 eMMC 的 0 ~ 4780 扇区区间；
- 此时如果第二行勾选的镜像从 `0x00000000`（第 0 扇区）起始全盘写入，工具判定该写操作会把刚刚写入的 IDB 破坏，因此强制拦截。
- **然而，我们打包的 `fnnas_honghe_rk3588_emmc_direct.img` 在第 64 扇区已内嵌原厂 IDBLoader、第 16384 扇区已内嵌 FIT U-Boot**，不需要也不应该让工具再单独烧写一次 IDB！

#### 极简解决方案 (只需 1 步)
1. **取消勾选第 1 行 Loader**（将开头的 ☑ 改为 ⬜，但路径 `MiniLoaderAll.bin` 保持不变）；
2. **保持勾选第 2 行 system**（起始地址 `0x00000000`，路径指向 `fnnas_honghe_rk3588_emmc_direct.img`）；
3. **勾选下方的【强制按地址写】**；
4. 点击 **【执行】**，工具将直接全盘覆盖写入（`0% -> 100%`），顺利完成烧录！

---

## 2. 飞牛 NAS (FNOS) 单文件 eMMC 直刷极简流程

针对鸿合 RK3588 板载 16GB eMMC，我们已将 Armbian/FnNAS 核心、6.12.41 鸿合硬件适配内核、Rockchip IDBLoader 以及 FIT U-Boot 融合成单个直刷全盘镜像，无需通过 U 盘转接，直接通过 USB OTG 线一键全量写入板载闪存。

### 2.1 固件文件清单
- **MiniLoader 通信引导**: `E:\logcode\honghe_rk3588\MiniLoaderAll.bin`
- **全量系统镜像**: `E:\logcode\honghe_rk3588\fnnas_honghe_rk3588_emmc_direct.img` (4.6GB)

### 2.2 RKDevTool 界面配置矩阵

请打开 `RKDevTool.exe`，切换到 **【下载镜像】** 页，配置如下：

| 行号 | 勾选状态 | 存储 | 起始地址 (Address) | 名字 (Name) | 路径 (Path) |
| :---: | :---: | :---: | :---: | :---: | :--- |
| **# 1** | ⬜ **(不勾选)** | 空 | 空白 | **`Loader`** | `E:\logcode\honghe_rk3588\MiniLoaderAll.bin` |
| **# 2** | ☑ **(勾选)** | 空 | **`0x00000000`** | **`system`** | `E:\logcode\honghe_rk3588\fnnas_honghe_rk3588_emmc_direct.img` |
| **# 3~11** | ⬜ **(全部不勾选)** | - | - | - | （留空或取消勾选） |

> [!IMPORTANT]
> 必须勾选界面底部的 **`强制按地址写`** 复选框！

```
界面示意:
[ ]  0x00000000    Loader    E:\logcode\honghe_rk3588\MiniLoaderAll.bin
[*]  0x00000000    system    E:\logcode\honghe_rk3588\fnnas_honghe_rk3588_emmc_direct.img
---------------------------------------------------------------------------------------
[*] 强制按地址写               [ 执行 ]
```

### 2.3 开始烧录与验证
1. 确认软件底部显示：`发现一个LOADER设备`；
2. 点击 **【执行】** 按钮；
3. 右侧日志区将依次显示：
   ```text
   测试设备成功
   校验芯片成功
   获取FlashInfo成功
   写入数据...(0% -> 100%)
   下载完成
   ```
4. 耗时约 1~2 分钟。写入完成后，设备将自动重启；
5. 拔出前面板 OTG 数据线，插入网线，在同一局域网的路由器后台查找名为 `fnnas` 的 IP 地址，在浏览器中访问即可进入飞牛初始配置向导！

---

## 3. 设备进入 LOADER 刷机模式的正确方法

### 3.1 物理连接
* 使用 **USB Type-A 公对公数据线**，一端插入电脑 USB 3.0 接口，另一端插入 RK3588 前面板标有 **OTG** 的接口。
* 接好 DC 12V 电源适配器。

### 3.2 模式进入方式对照表

| 进入方式 | 前置条件 | 具体操作 | 适用场景 |
| :--- | :--- | :--- | :--- |
| **命令切换 (推荐)** | 设备已在 Android 系统且网络/USB ADB 通畅 | 执行 `adb reboot loader` | 日常维护、初次刷机 |
| **按键组合法** | 设备处于任何断电状态 | 拔电源 -> 用卡针长按前面板 **Reset 孔** -> 插电源保持 3~5 秒 -> 松开 Reset | 系统卡死、刷错固件脱困 |
| **Maskrom 触点法** | eMMC 引导彻底损坏，Loader 不响应 | 断电 -> 短接核心板 eMMC 附近的 Maskrom 触点/按键 -> 上电保持 3 秒 -> 松开 | 灾难级救砖 |

---

## 4. Android 原厂系统分区还原与全量回滚

如果未来需要从飞牛 NAS 完全恢复回原厂 Android 系统，有两种回滚方式：

### 4.1 方案 A：逐分区精细恢复 (保留用户数据)
1. 启动 `RKDevTool.exe`，进入【下载镜像】页面；
2. 在列表空白处点击鼠标右键，选择 **“导入配置”**，导入 `E:\logcode\honghe_rk3588\backup\parameter.txt`；
3. 依次选择 `E:\logcode\honghe_rk3588\backup\` 下对应的镜像文件：
   - `uboot` -> `uboot.img` (0x00004000)
   - `trust` -> `trust.img` (0x00006000)
   - `boot` -> `boot.img` (0x0000C800)
   - `super` -> `super.img` (0x001D8800)
4. 点击【执行】即可按分区恢复。

### 4.2 方案 B：全盘底层扇区无损还原 (推荐，100% 克隆原状)
使用备份中 14.56GB 的物理层镜像 `mmcblk0_full.raw`：
1. 列表第 1 行配置：
   - 名字：`Loader`，路径：`MiniLoaderAll.bin`，**不勾选**；
2. 列表第 2 行配置：
   - 名字：`system`，地址：`0x00000000`，路径：`/data/sata/android_backup/mmcblk0_full.raw`（或本地物理镜像），**勾选**；
3. 勾选 **`强制按地址写`**，点击【执行】；
4. 写入完成后，eMMC 每一个扇区均与出厂时 100% 严格一致（包含完整 Android 分区表、签名及系统状态）。

---

## 5. 备份镜像完整性与分区映射表

### 5.1 备份镜像校验记录
| 镜像文件 | 物理字节数 | 校验特征 / Magic 分析 | 结论 |
| :--- | :--- | :--- | :--- |
| **`gpt_loader_16M.img`** | 16,777,216 B | 偏移 510 字节 `0x55AA` MBR 签名；第 1 扇区 `EFI PART` GPT 头 | **有效**，含底层引导与分区表 |
| **`boot.img`** | 41,943,040 B | 头部为标准 `ANDROID!` (v2 头)，内核体 37,150,728 字节 | **有效**，原厂 Linux 5.10.110 内核 |
| **`uboot.img`** | 4,194,304 B | 头部为标准 FIT 镜像魔数 `0xd00dfeed` | **有效**，RK3588 U-Boot 二进制 |
| **`trust.img`** | 4,194,304 B | ARM Trusted Firmware BL31 & OP-TEE | **有效** |
| **`dtbo.img`** | 4,194,304 B | DTBO Table 标准魔数 `0xd7b7ab1e` | **有效** |
| **`vbmeta.img`** | 1,048,576 B | Android Verified Boot 签名 `AVB0` | **有效** |
| **`super.img`** | 3,263,168,512 B | 偏移 0x1000 处含 LP 动态分区魔数 `0x616c4467` | **有效**，含 system/vendor |
| **`mmcblk0_full.raw`** | 15,634,268,160 B | MD5: `fd95b846d5bb48b2823f619020e7181f` | **物理全盘镜像** |

### 5.2 RKDevTool 分区烧录地址映射表
| 序号 | 分区名称 (Name) | 对应备份文件 | 烧录起始地址 (Address) | 分区大小 |
| :---: | :--- | :--- | :---: | :--- |
| **01** | `security` | `security.img` | `0x00002000` | 4 MB |
| **02** | `uboot` | `uboot.img` | `0x00004000` | 4 MB |
| **03** | `trust` | `trust.img` | `0x00006000` | 4 MB |
| **04** | `misc` | `misc.img` | `0x00008000` | 4 MB |
| **05** | `dtbo` | `dtbo.img` | `0x0000A000` | 4 MB |
| **06** | `vbmeta` | `vbmeta.img` | `0x0000C000` | 1 MB |
| **07** | `boot` | `boot.img` | `0x0000C800` | 40 MB |
| **08** | `recovery` | `recovery.img` | `0x00020800` | 108 MB |
| **09** | `backup` | `backup.img` | `0x00056800` | 372 MB |
| **10** | `cache` | `cache.img` | `0x00110800` | 384 MB |
| **11** | `metadata` | `metadata.img` | `0x001D0800` | 16 MB |
| **12** | `super` | `super.img` | `0x001D8800` | ~3.04 GB |

---

## 6. 极端变砖与 Maskrom 底层救砖

若在调试过程中因误擦除导致设备开机黑屏、Loader 模式无法进入：
1. 打开 `RKDevTool.exe`；
2. 拔掉设备电源；
3. 用镊子短接主板上的 **Maskrom 触点**（或按住 Maskrom 微动按键）；
4. 插入 DC 电源上电，持续 2~3 秒后松开短接；
5. RKDevTool 底部会显示：**`发现一个MASKROM设备`**；
6. 在【下载镜像】界面：
   - 勾选第 1 行 `Loader` 并选中 `MiniLoaderAll.bin`；
   - 勾选第 2 行 `system` 并选中 `fnnas_honghe_rk3588_emmc_direct.img`（起始地址 `0x00000000`）；
   - 在 Maskrom 模式下，工具允许先写入 Loader 重新初始化 Flash，随后自动切入 Loader 写入系统，彻底复活设备！

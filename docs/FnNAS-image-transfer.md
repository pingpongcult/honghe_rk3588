# FnNAS 镜像下载与校验

FnNAS 默认以原始二进制 SSH 流下载 `.img`，不经过远端 gzip 或本地解压。SSH 连接关闭压缩，采用 16 MiB 通道窗口、256 KiB 最大包和 1 MiB 文件读写块，避免 SFTP 小请求节奏限制吞吐。Ubuntu 与 Armbian 的构建代码不受此修改影响。

```powershell
# 构建、直传并校验；默认保存到当前工程 output/fnnas
.\Build-FnNAS.ps1 -Version fnnas_test_02
# 只下载已在服务器生成的版本
.\Build-FnNAS.ps1 -Version v05_fnos0701_boot_observer -FetchOnly
# 低带宽链路仍可显式使用旧 gzip 路径
.\Build-FnNAS.ps1 -Version fnnas_test_03 -Transfer gzip
```

原始流写入 `.img.part`，检查远端退出码、文件长度，再从本地文件完整读回计算 SHA-256。全部匹配后才更名为正式镜像。失败会保留临时文件供排查，下次重试会重新下载；当前不提供断点续传。下载前检查可用磁盘空间。SSH 密码仍通过交互或当前进程环境变量提供，不写入配置。

## 2026-10-20 完整镜像实测

文件为 v05_fnos0701_boot_observer，大小 3,859,808,256 字节，SHA-256 为 `6f6cbf1b9ee14dbe3f83f64b82701218206bc97d4befa05dbf4a993391e5da1e`。

| 阶段 | 实测 |
| --- | --- |
| 原始镜像下载并写入临时文件 | 33.69 秒，114.6 MB/s（十进制） |
| 本地 SHA-256 完整读回 | 2.56 秒 |
| 压缩 / 解压 | 均为 0 秒 |

这不是完整构建耗时，也不包含远端预先计算哈希、SSH 建连等时间。不同链路和磁盘下速度会变化。实测报告在 `log/validation/fnnas-raw-transfer-benchmark.json`；错误哈希和截断长度均已验证会拒绝发布正式文件，结果在 `fnnas-raw-transfer-failures.json`。

正常下载会在输出目录保存 `transfer-<version>.json`。本地已有同名镜像且哈希匹配时直接复用，不重复传输。

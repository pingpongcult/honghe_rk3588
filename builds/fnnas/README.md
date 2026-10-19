# FnNAS 实验构建

入口：Build-FnNAS.ps1。源码与 Ubuntu 独立，不从 Ubuntu 目录导入代码。配置位于 configs/fnnas，本地镜像 output/fnnas，设备树 dts/fnnas，服务器 project/fnnas-experimental 和 output/fnnas。

正常构建使用 build.json；automatic-diagnostics.json 只生成自动诊断镜像，主动停在 initramfs。v27_mount_diagnostics 在挂载失败后打印内核日志，只在 blockdev 确認只读后尝试去掉 nologreplay；立即失败不会阻止后续驱动检查，操作超时则等待心跳，不卸载驱动。

现有诊断结果：内核持续输出心跳，ttyS2 RX 为 0，Btrfs ro,nologreplay 挂载 Invalid argument。尚未证明根分区损坏，尚未完成 FnNAS 正常启动验证。

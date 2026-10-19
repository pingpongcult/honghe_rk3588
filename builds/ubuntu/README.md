# Ubuntu 稳定构建

入口：Build-Ubuntu.ps1。源码取自已上板验证的 v16_dhcp 独立快照，stable-lock.json 在构建前检查所有源码哈希。此次分离只调整入口路径和系统防混用检查；设备树重新生成后与 v16 字节一致，未重新构建完整 Ubuntu 镜像。

配置位于 configs/ubuntu/stable.json。本地镜像 output/ubuntu，设备树 dts/ubuntu，服务器 project/ubuntu-stable 和 output/ubuntu。FnNAS 改动不得写入此目录。

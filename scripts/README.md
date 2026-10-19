# 脚本目录

活动构建源码已分离到 builds/ubuntu/src 和 builds/fnnas/src，分别通过根目录 Build-Ubuntu.ps1 和 Build-FnNAS.ps1 调用。

01_device_probe、02_backup_verify、03_dts_extract、05_firmware_pack 为独立硬件资料工具；06_remote_tools 为通用远程及差分工具。

archive/shared_build_legacy_20261011 保存原共用流水线，仅供历史参考，不再作为构建入口。

> 后续实机发现初始化后重启无法匹配旧PARTUUID。v10起针对板载eMMC改用固定设备路径，并验证mmc0别名；本页记录的是早期首次挂载问题，当前方案见 [硬件恢复与重启修正](FnNAS-0701-hardware-restoration.md)。

# FnNAS 0701：无 initramfs 时的根分区启动参数

2026-10-19，v01_fnos0701 在 kernel 6.18.18.c1145-trim 挂载根文件系统阶段 panic，调用栈包括 mount_root_generic、mount_root 和 prepare_namespace。用户提供的是 panic 尾部，没有包含 VFS 的具体错误行。

对服务器成品只读检查发现一个确定的配置错误：启动分区没有 uInitrd/initrd.img，extlinux 和 boot.cmd 却仍传 root=UUID=文件系统UUID。Linux 内核早期块设备查找支持 PARTUUID、PARTLABEL 和设备编号/设备路径，不解析文件系统 UUID；后者通常由 initramfs 用户空间解析。[Linux v6.18 early-lookup.c](https://github.com/torvalds/linux/blob/v6.18/block/early-lookup.c)

原基础镜像 grub 菜单同样没有 initrd 行，使用 root=/dev/nvme0n1p2。不能照搬该设备名到 eMMC。新内核的 CONFIG_MMC、CONFIG_MMC_BLOCK、CONFIG_MMC_SDHCI、CONFIG_MMC_SDHCI_OF_DWCMSHC、CONFIG_BTRFS_FS 均为 y，支持直接挂载根分区；根分区可只读挂载，/sbin/init 指向 systemd，模块目录与 c1145 内核匹配。

FnNAS 构建现在在缺少 initramfs 时验证上述内置驱动，再读取新成品第二分区的 PARTUUID，用于 extlinux 和 boot.cmd；有 initramfs 的构建仍使用文件系统 UUID。fstab 仍使用文件系统 UUID，两种 UUID 用途不同。

核对脚本同步验证启动参数与实际分区标识一致，检查两份启动配置、根文件系统、内核配置、模块和引导区。中间 v02 镜像因旧检查脚本只接受 root=UUID 而终止，没有作为交付版本。最终版为 v03_fnos0701_partuuid。

v03 的 e2fsck、Btrfs只读检查、GPT核对、原厂引导区回读和内核/模块/DTB检查通过。对应源码仅修改 builds/fnnas/src/build_ip105_images.sh 和 verify_ip105_images.sh。此结论确认启动参数错误已修正，不证明设备上后续 USB、PCIe、网口、HDMI 或 FnNAS 用户空间已通过启动验收；需重新烧录并保留完整串口日志。

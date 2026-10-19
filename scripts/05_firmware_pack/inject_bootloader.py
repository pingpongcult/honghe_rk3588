#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Rockchip RK3588 全盘直刷镜像引导注入工具 (Bootloader Injector)
用于将原厂提取的 IDBLoader (LBA 64)、FIT U-Boot (LBA 16384) 及 Trust (LBA 24576)
精确注入到通用 Armbian / FnNAS raw 镜像的预留引导扇区中，生成供 RKDevTool 0x00000000 单文件直刷的 eMMC 镜像。
"""

import os
import sys
import shutil
import argparse


def inject_bootloader(base_img, output_img, backup_dir=None, loader_bin=None, uboot_img=None, trust_img=None):
    """
    执行底层引导扇区注入。
    :param base_img: 原始系统镜像路径 (.img)
    :param output_img: 输出的目标直刷镜像路径 (.img)
    :param backup_dir: 包含 gpt_loader_16M.img, uboot.img, trust.img 的目录
    :param loader_bin: 单独指定的 loader 二进制
    :param uboot_img: 单独指定的 uboot 镜像
    :param trust_img: 单独指定的 trust 镜像
    """
    if not os.path.exists(base_img):
        raise FileNotFoundError(f"Base image not found: {base_img}")

    if backup_dir:
        if not loader_bin:
            loader_bin = os.path.join(backup_dir, "gpt_loader_16M.img")
        if not uboot_img:
            uboot_img = os.path.join(backup_dir, "uboot.img")
        if not trust_img:
            trust_img = os.path.join(backup_dir, "trust.img")

    # 如果输入输出不同，先复制
    if os.path.abspath(base_img) != os.path.abspath(output_img):
        print(f"[*] 复制基础镜像: {base_img} -> {output_img} ...")
        shutil.copyfile(base_img, output_img)
        print("[+] 复制完成")

    with open(output_img, "r+b") as f_target:
        # 1. 注入 IDBLoader: 扇区 64 (0x40 = 32KB 偏移)
        if loader_bin and os.path.exists(loader_bin):
            print(f"[*] 注入 IDBLoader: {loader_bin} -> 扇区 64 (32KB)...")
            with open(loader_bin, "rb") as f_src:
                # 若来自 gpt_loader_16M.img，跳过前64扇区
                if "gpt_loader" in os.path.basename(loader_bin):
                    f_src.seek(512 * 64)
                loader_data = f_src.read(512 * 16320)
                f_target.seek(512 * 64)
                f_target.write(loader_data)
            print("[+] IDBLoader 注入成功")

        # 2. 注入 FIT U-Boot: 扇区 16384 (0x4000 = 8MB 偏移)
        if uboot_img and os.path.exists(uboot_img):
            print(f"[*] 注入 U-Boot: {uboot_img} -> 扇区 16384 (8MB)...")
            with open(uboot_img, "rb") as f_src:
                uboot_data = f_src.read()
                f_target.seek(512 * 16384)
                f_target.write(uboot_data)
            print("[+] U-Boot 注入成功")

        # 3. 注入 Trust (如独立): 扇区 24576 (0x6000 = 12MB 偏移)
        if trust_img and os.path.exists(trust_img):
            print(f"[*] 注入 Trust: {trust_img} -> 扇区 24576 (12MB)...")
            with open(trust_img, "rb") as f_src:
                trust_data = f_src.read()
                f_target.seek(512 * 24576)
                f_target.write(trust_data)
            print("[+] Trust 注入成功")

        # 校验关键魔数
        print("\n[*] 校验目标镜像头部扇区特征:")
        f_target.seek(512 * 64)
        sec64 = f_target.read(16)
        f_target.seek(512 * 16384)
        sec16384 = f_target.read(16)

        print(f"    - Sector 64 (IDBLoader Header): {sec64}")
        print(f"    - Sector 16384 (U-Boot Header): {sec16384}")

    print(f"\n[SUCCESS] 直刷镜像就绪，可使用 RKDevTool 0x00000000 单文件全量写入: {output_img}")


def main():
    parser = argparse.ArgumentParser(description="RK3588 eMMC 直刷镜像引导注入工具")
    parser.add_argument("--base", default=r"E:\logcode\honghe_rk3588\fnnas_honghe_rk3588_emmc_direct.img", help="基础系统镜像路径")
    parser.add_argument("--out", default=r"E:\logcode\honghe_rk3588\fnnas_honghe_rk3588_emmc_direct.img", help="输出目标镜像路径")
    parser.add_argument("--backup-dir", default=r"E:\logcode\honghe_rk3588\backup", help="备份文件目录")
    args = parser.parse_args()

    inject_bootloader(
        base_img=args.base,
        output_img=args.out,
        backup_dir=args.backup_dir
    )


if __name__ == "__main__":
    main()

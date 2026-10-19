#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Rockchip RK3588 备份镜像完整性与魔数校验工具
支持验证 MBR/GPT、Android boot.img (v2)、FIT U-Boot、AVB vbmeta、DTBO 及动态分区 super.img。
"""

import os
import sys
import struct
import argparse


def check_file(backup_dir, fname):
    fpath = os.path.join(backup_dir, fname)
    if not os.path.exists(fpath):
        print(f"[-] {fname}: NOT FOUND")
        return False
    size = os.path.getsize(fpath)
    with open(fpath, "rb") as f:
        header = f.read(512)

    print(f"\n[+] 校验文件: {fname} | 大小: {size:,} 字节 ({size / 1024 / 1024:.2f} MB)")
    magic_hex = header[:16].hex(" ")
    magic_ascii = "".join([chr(b) if 32 <= b <= 126 else "." for b in header[:16]])
    print(f"    头部16字节: {magic_hex}  |  '{magic_ascii}'")

    if fname == "boot.img":
        magic = header[:8]
        if magic == b"ANDROID!":
            header_version = struct.unpack("<I", header[40:44])[0]
            kernel_size = struct.unpack("<I", header[8:12])[0]
            ramdisk_size = struct.unpack("<I", header[16:20])[0]
            print(f"    --> [通过] 标准 Android Boot 镜像 (Header Version: {header_version})")
            print(f"    --> 内核大小: {kernel_size:,} 字节, Ramdisk 大小: {ramdisk_size:,} 字节")
        else:
            print(f"    [!] 非标准 boot.img 魔数: {magic}")

    elif fname == "gpt_loader_16M.img":
        mbr_sig = header[510:512]
        if mbr_sig == b"\x55\xaa":
            print("    --> [通过] 有效 MBR 签名 (0x55AA 位于偏移 510)")
        with open(fpath, "rb") as f:
            f.seek(512)
            gpt_hdr = f.read(8)
            if gpt_hdr == b"EFI PART":
                print("    --> [通过] 有效 GPT 头部 (EFI PART 位于第 1 扇区)!")

    elif fname == "uboot.img":
        if b"RK35" in header or header[:4] == b"\xd0\x0d\xfe\xed" or b"LOAD" in header:
            print("    --> [通过] 有效 FIT / Rockchip U-Boot 镜像!")
        else:
            print(f"    --> 头部特征: {magic_ascii}")

    elif fname == "dtbo.img":
        magic_val = struct.unpack(">I", header[:4])[0]
        if magic_val == 0xd7b7ab1e:
            print("    --> [通过] 有效 DTBO Table 签名 (Magic: 0xd7b7ab1e)!")
        else:
            print(f"    --> DTBO Magic: 0x{magic_val:08x}")

    elif fname == "vbmeta.img":
        if header[:4] == b"AVB0":
            print("    --> [通过] 有效 Android Verified Boot (AVB0) 签名!")
        else:
            print(f"    --> vbmeta Magic: {header[:4]}")

    elif fname == "super.img":
        with open(fpath, "rb") as f:
            f.seek(4096)
            lp_hdr = f.read(4)
            if lp_hdr == b"\x67\x44\x6c\x61" or lp_hdr == b"gLla" or lp_hdr == b"alDg":
                print("    --> [通过] 有效 Android LP 动态分区魔数 (0x616c4467)!")
            else:
                print(f"    --> Super 4096 偏移魔数: {lp_hdr}")
    return True


def main():
    parser = argparse.ArgumentParser(description="RK3588 固件备份完整性校验工具")
    parser.add_argument("--dir", default=r"E:\logcode\honghe_rk3588\backup", help="备份镜像所在目录")
    args = parser.parse_args()

    files = [
        "gpt_loader_16M.img",
        "boot.img",
        "uboot.img",
        "trust.img",
        "misc.img",
        "dtbo.img",
        "vbmeta.img",
    ]

    print(f"=== 开始验证备份目录: {args.dir} ===")
    for f in files:
        check_file(args.dir, f)
    print("\n=== 备份校验完成 ===")


if __name__ == "__main__":
    main()

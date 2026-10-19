#!/usr/bin/env python3
"""
Parse GPT partition table from gpt_loader_16M.img to get exact sector offsets for RKDevTool.
"""
import struct

gpt_file = r"E:\logcode\honghe_rk3588\backup\gpt_loader_16M.img"

with open(gpt_file, "rb") as f:
    f.seek(512) # LBA 1
    gpt_header = f.read(512)
    sig = gpt_header[:8]
    if sig != b"EFI PART":
        print("[-] Invalid GPT signature")
        exit(1)
    
    part_entry_lba = struct.unpack("<Q", gpt_header[72:80])[0]
    num_part_entries = struct.unpack("<I", gpt_header[80:84])[0]
    part_entry_size = struct.unpack("<I", gpt_header[84:88])[0]
    
    print(f"[+] GPT Header OK: Entries start LBA={part_entry_lba}, Count={num_part_entries}, EntrySize={part_entry_size}")
    
    f.seek(part_entry_lba * 512)
    
    print("\n" + "="*85)
    print(f"{'Idx':<4} {'Partition Name':<16} {'Start Sector':<16} {'End Sector':<16} {'Size (MB)':<12} {'RKDevTool Hex'}")
    print("="*85)

    parameter_lines = []

    for i in range(num_part_entries):
        entry = f.read(part_entry_size)
        type_guid = entry[:16]
        if type_guid == b"\x00" * 16:
            continue
        first_lba = struct.unpack("<Q", entry[32:40])[0]
        last_lba = struct.unpack("<Q", entry[40:48])[0]
        name_raw = entry[56:128]
        name = name_raw.decode("utf-16-le").rstrip("\x00")
        
        sectors = last_lba - first_lba + 1
        size_mb = (sectors * 512) / (1024 * 1024)
        hex_addr = f"0x{first_lba:08X}"
        hex_len = f"0x{sectors:08X}"

        print(f"{i+1:<4} {name:<16} {first_lba:<16} {last_lba:<16} {size_mb:<12.2f} {hex_addr}")
        parameter_lines.append(f"{hex_len}@{hex_addr}({name})")

    print("="*85)

    print("\n[+] Rockchip parameter-style partition definition:")
    print("CMDLINE: mtdparts=rk29xxnand:" + ",".join(parameter_lines))


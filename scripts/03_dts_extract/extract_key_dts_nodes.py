#!/usr/bin/env python3
"""
Extract key device nodes from decompiled DTS to verify peripherals.
"""
import re

dts_file = r'E:\logcode\honghe_rk3588\probe_info\honghe_rk3588_live.dts'

with open(dts_file, 'r', encoding='utf-8', errors='replace') as f:
    text = f.read()

def extract_node(node_name):
    print(f"\n==================== NODE: {node_name} ====================")
    pattern = rf'({node_name}\s*\{{[^{{}}]*(\{{[^{{}}]*\}}[^{{}}]*)*\}});'
    # Try regex or brace matcher
    pos = text.find(node_name)
    if pos == -1:
        print("Not found directly, searching substring...")
        matches = [m.start() for m in re.finditer(re.escape(node_name), text)]
        for m in matches[:3]:
            print("--- match near pos", m)
            print(text[m-50:m+400])
        return

    # Find start brace
    start_brace = text.find('{', pos)
    if start_brace == -1:
        return
    count = 1
    idx = start_brace + 1
    while idx < len(text) and count > 0:
        if text[idx] == '{':
            count += 1
        elif text[idx] == '}':
            count -= 1
        idx += 1
    print(text[pos:idx])

nodes = [
    "pwm-fan",
    "jw_io_control",
    "sata@fe220000",
    "ethernet@fe1b0000",
    "pcie@fe150000",
    "pcie@fe160000",
    "pcie@fe170000",
    "pcie@fe180000",
    "pcie@fe190000",
    "es8316-sound",
    "lt6911uxc@2b"
]

for n in nodes:
    extract_node(n)

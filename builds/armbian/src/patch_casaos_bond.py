"""Let CasaOS enumerate the addressed bond instead of its unaddressed slaves."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess

FUNCTION = '''GetNetCard() {
  # HongHe: the LAN address belongs to bond0, not its physical slaves.
  if [ "$1" = "1" ]; then
    ls /sys/devices/virtual/net 2>/dev/null
    return
  fi
  local primary name path
  primary=$(ip -4 route show default | awk '{for(i=1;i<=NF;i++) if($i=="dev") {print $(i+1); exit}}')
  if [ -n "$primary" ] && [ -d "/sys/class/net/$primary" ] && [ ! -e "/sys/class/net/$primary/master" ]; then
    printf '%s\\n' "$primary"
  fi
  for path in /sys/class/net/*; do
    [ -d "$path" ] || continue
    name=${path##*/}
    [ "$name" != "$primary" ] || continue
    [ ! -e "$path/master" ] || continue
    if [ -d "$path/device" ] || [ -d "$path/bonding" ]; then
      printf '%s\\n' "$name"
    fi
  done
}'''


def patch(root):
    root = Path(root)
    path = root / 'usr/share/casaos/shell/helper.sh'
    original = path.read_text()
    if '# HongHe: the LAN address belongs' in original:
        return
    updated, count = re.subn(r'GetNetCard\(\) \{.*?^\}', lambda _: FUNCTION,
                            original, count=1, flags=re.M | re.S)
    assert count == 1, 'Unsupported CasaOS helper; no change made'
    saved = root / 'etc/honghe/original-casaos-helper.sh'
    saved.parent.mkdir(parents=True, exist_ok=True)
    if not saved.exists(): shutil.copy2(path, saved)
    path.write_text(updated)
    subprocess.run(['bash', '-n', str(path)], check=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--root', required=True)
    patch(p.parse_args().root)

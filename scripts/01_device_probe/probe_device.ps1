# Device Probe Script for RK3588 (192.168.1.6:5555)
$ErrorActionPreference = "Continue"

$adb = (Get-ChildItem -Path "E:\" -Filter "adb.exe" -Recurse -Depth 4 -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
$dev = "192.168.1.6:5555"
$outDir = "E:\logcode\honghe_rk3588\probe_info"

if (-not (Test-Path $outDir)) {
    New-Item -ItemType Directory -Path $outDir -Force | Out-Null
}

function Run-AdbShell($cmd, $outFile) {
    Write-Host "Running: $cmd -> $outFile"
    & $adb -s $dev shell $cmd | Out-File -FilePath "$outDir\$outFile" -Encoding utf8
}

Write-Host "=== 1. System & Hardware Props ==="
Run-AdbShell "getprop" "getprop.txt"
Run-AdbShell "uname -a; cat /proc/version" "version.txt"
Run-AdbShell "cat /proc/cpuinfo" "cpuinfo.txt"
Run-AdbShell "cat /proc/meminfo" "meminfo.txt"
Run-AdbShell "df -h" "df.txt"
Run-AdbShell "mount" "mount.txt"

Write-Host "=== 2. Partitions & Storage ==="
Run-AdbShell "cat /proc/partitions" "partitions.txt"
Run-AdbShell "ls -la /dev/block/by-name/" "by_name.txt"
Run-AdbShell "ls -la /dev/block/platform/*/by-name/" "platform_by_name.txt"
Run-AdbShell "ls -la /dev/block/" "block_all.txt"

Write-Host "=== 3. Peripherals & Busses ==="
Run-AdbShell "lspci -vvv 2>&1 || lspci" "lspci.txt"
Run-AdbShell "lsusb -v 2>&1 || lsusb" "lsusb.txt"
Run-AdbShell "ip addr; ip link" "network.txt"
Run-AdbShell "ifconfig -a" "ifconfig.txt"
Run-AdbShell "dmesg" "dmesg.txt"

Write-Host "=== 4. Device Tree Extraction ==="
# Check fdt
& $adb -s $dev shell "ls -l /sys/firmware/fdt"
& $adb -s $dev pull /sys/firmware/fdt "$outDir\fdt.dtb"

Write-Host "Probe completed. Check $outDir"

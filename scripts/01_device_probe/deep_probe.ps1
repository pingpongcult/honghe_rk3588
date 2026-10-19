# Deep peripheral probe for RK3588
$adb = (Get-ChildItem -Path "E:\" -Filter "adb.exe" -Recurse -Depth 4 -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
$dev = "192.168.1.6:5555"
$outDir = "E:\logcode\honghe_rk3588\probe_info"

function Run-Cmd($cmd, $outFile) {
    Write-Host "-> $cmd"
    & $adb -s $dev shell $cmd | Out-File -FilePath "$outDir\$outFile" -Encoding utf8
}

Write-Host "=== 1. Audio Probe (ES8336) ==="
Run-Cmd "cat /proc/asound/cards; cat /proc/asound/devices; cat /proc/asound/pcm" "audio_cards.txt"
Run-Cmd "tinymix || amixer" "audio_tinymix.txt"

Write-Host "=== 2. I2C Buses & Chips ==="
Run-Cmd "i2cdetect -l || ls -la /sys/bus/i2c/devices/" "i2c_devices.txt"
Run-Cmd "cat /sys/bus/i2c/devices/*/name" "i2c_names.txt"

Write-Host "=== 3. SATA / Storage PHY ==="
Run-Cmd "dmesg | grep -iE 'sata|ahci|scsi|ata'" "sata_dmesg.txt"

Write-Host "=== 4. Ethernet & PHY Details ==="
Run-Cmd "dmesg | grep -iE 'r8169|rtl8111|rtl8211|gmac|stmmac|phy'" "eth_dmesg.txt"
Run-Cmd "cat /sys/class/net/*/address; cat /sys/class/net/*/speed 2>&1" "net_status.txt"

Write-Host "=== 5. Thermal & PWM Fan ==="
Run-Cmd "cat /sys/class/thermal/thermal_zone*/type; cat /sys/class/thermal/thermal_zone*/temp" "thermal_zones.txt"
Run-Cmd "ls -la /sys/class/hwmon/ /sys/class/thermal/cooling_device*" "fan_devices.txt"
Run-Cmd "cat /sys/class/thermal/cooling_device*/type; cat /sys/class/thermal/cooling_device*/cur_state" "cooling_status.txt"

Write-Host "=== 6. Video Input / Output (HDMI-RX / HDMI-TX) ==="
Run-Cmd "dmesg | grep -iE 'hdmi|hdmirx|lt6911|lt7911|dw-hdmi|drm'" "video_dmesg.txt"
Run-Cmd "cat /sys/class/drm/*/status" "drm_status.txt"
Run-Cmd "ls -la /dev/video*" "video_devices.txt"

Write-Host "=== 7. GPIO & Keys ==="
Run-Cmd "cat /sys/kernel/debug/gpio" "gpio_dump.txt"

Write-Host "=== Deep Probe Completed ==="

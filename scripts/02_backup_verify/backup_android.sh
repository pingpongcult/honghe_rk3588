#!/system/bin/sh
# Backup script for RK3588 Android system to /data/sata/android_backup
set -e

BACKUP_DIR="/data/sata/android_backup"
PART_DIR="$BACKUP_DIR/partitions"

mkdir -p "$PART_DIR"
cd "$BACKUP_DIR"

echo "==========================================="
echo "[+] Starting Android Partition Backup..."
echo "==========================================="

# 1. Backup GPT header (first 16MB)
echo "[*] Dumping GPT & Loader header (16MB)..."
dd if=/dev/block/mmcblk0 of="$PART_DIR/gpt_loader_16M.img" bs=1M count=16 status=none

# 2. Backup boot0 and boot1
if [ -e /dev/block/mmcblk0boot0 ]; then
    echo "[*] Dumping mmcblk0boot0..."
    dd if=/dev/block/mmcblk0boot0 of="$PART_DIR/mmcblk0boot0.img" bs=1M status=none || true
fi
if [ -e /dev/block/mmcblk0boot1 ]; then
    echo "[*] Dumping mmcblk0boot1..."
    dd if=/dev/block/mmcblk0boot1 of="$PART_DIR/mmcblk0boot1.img" bs=1M status=none || true
fi

# 3. Backup named partitions
PARTS="security uboot trust misc dtbo vbmeta boot recovery backup metadata super"

for p in $PARTS; do
    if [ -e "/dev/block/by-name/$p" ]; then
        echo "[*] Dumping partition: $p ..."
        dd if="/dev/block/by-name/$p" of="$PART_DIR/${p}.img" bs=4M status=none
    else
        echo "[-] Partition $p not found!"
    fi
done

echo "==========================================="
echo "[+] Named partitions dumped successfully!"
echo "==========================================="

# 4. Dump entire eMMC device (14.56 GB)
echo "[*] Dumping FULL eMMC (/dev/block/mmcblk0) to $BACKUP_DIR/mmcblk0_full.raw ..."
dd if=/dev/block/mmcblk0 of="$BACKUP_DIR/mmcblk0_full.raw" bs=4M

echo "==========================================="
echo "[+] Generating MD5 checksums..."
echo "==========================================="
cd "$PART_DIR"
md5sum *.img > "$BACKUP_DIR/partitions_md5.txt"

cd "$BACKUP_DIR"
md5sum mmcblk0_full.raw > "$BACKUP_DIR/full_raw_md5.txt"

echo "==========================================="
echo "[+] Backup Completed! Summary:"
ls -lh "$BACKUP_DIR"
ls -lh "$PART_DIR"
echo "==========================================="

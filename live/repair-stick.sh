#!/bin/sh
# Repair a kiosk stick that stops at "error: unknown filesystem ... grub rescue>"
# after a power cut, without re-making it (the saved settings, admin password and
# device ID stay). Run as root on any Linux PC (a Linux live USB is fine) with the
# kiosk stick plugged in:
#   sudo sh repair-stick.sh /dev/sdX        (the whole stick, not /dev/sdX1)
# Find sdX with: lsblk -o NAME,SIZE,LABEL   (the stick has KIOSKEFI and KIOSKDATA)
#
# What it does: the boot partition (FAT) keeps a spare copy of its first sector.
# A power cut while that sector was being written leaves it blank or garbled, and
# GRUB can no longer read the partition. This copies the spare back, then lets
# fsck.fat and e2fsck fix the rest. If that is not enough, re-make the stick.
# Power-cut repair 2026_12_02 -Aria (Via Claude)
set -eu

DISK=${1:-}
[ -b "$DISK" ] || { sed -n '4,6p' "$0"; exit 2; }
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 2; }
case "$(lsblk -dno TYPE "$DISK")" in disk|loop) ;; *) echo "Give the whole stick (/dev/sdX), not a partition."; exit 2;; esac

P1=$(lsblk -lnpo NAME "$DISK" | sed -n 2p)
P2=$(lsblk -lnpo NAME "$DISK" | sed -n 3p)
[ -n "$P1" ] && [ -n "$P2" ] || { echo "$DISK does not look like a kiosk stick (needs two partitions)."; exit 1; }
[ "$(blkid -s LABEL -o value "$P2" 2>/dev/null)" = KIOSKDATA ] || { echo "$P2 is not KIOSKDATA: not a kiosk stick, nothing changed."; exit 1; }
for p in "$P1" "$P2"; do
    if findmnt -rno TARGET "$p" >/dev/null 2>&1; then echo "$p is mounted: unmount it first (umount $p)."; exit 1; fi
done

# A FAT32 first sector: ends with 55 AA and says FAT32 at byte 82
fat32_sector() { # DEV SECTOR
    [ "$(dd if="$1" bs=1 skip=$(($2 * 512 + 82)) count=5 status=none)" = FAT32 ] &&
    [ "$(dd if="$1" bs=1 skip=$(($2 * 512 + 510)) count=2 status=none | od -An -tx1 | tr -d ' \n')" = 55aa ]
}

if fat32_sector "$P1" 0; then
    echo "Boot partition's first sector is fine."
elif fat32_sector "$P1" 6; then
    echo "Boot partition's first sector is damaged: restoring it from the spare copy."
    dd if="$P1" of="$P1" bs=512 skip=6 seek=0 count=1 conv=notrunc,fsync status=none
else
    echo "Boot partition's first sector and its spare are both damaged: re-make the stick."
    exit 1
fi

echo "Checking the boot partition (KIOSKEFI)..."
fsck.fat -a -w "$P1" || true
fsck.fat -n "$P1" >/dev/null 2>&1 || { echo "The boot partition still has errors: re-make the stick."; exit 1; }
echo "Checking the data partition (KIOSKDATA)..."
e2fsck -p "$P2" || [ $? -le 2 ] || { echo "The data partition has errors e2fsck could not fix: re-make the stick."; exit 1; }
sync
echo "Done. Put the stick back in the kiosk and start it."

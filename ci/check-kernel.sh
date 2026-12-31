#!/usr/bin/env bash
# Inspect the config that was packaged, including on a cache hit.
set -euo pipefail
[[ $# == 2 && -s $2 && ( $1 == true || $1 == false ) ]] || {
    echo 'Expected a trim selection and the single shared kernel .config' >&2
    exit 1
}
for feature in ARCH_ROCKCHIP MMC_BLOCK MMC_DW_ROCKCHIP EXT4_FS VFAT_FS BLK_DEV_LOOP \
    SCSI BLK_DEV_SD USB_STORAGE USB_UAS USB_DWC2 USB_DWC3 USB_NET_DRIVERS \
    DWMAC_ROCKCHIP ROCKCHIP_PHY LEDS_GPIO LEDS_TRIGGER_NETDEV \
    DRM_ROCKCHIP ROCKCHIP_DW_HDMI DRM_LIMA \
    VIDEO_ROCKCHIP_VDEC VIDEO_HANTRO SWAP ZRAM ZRAM_WRITEBACK ZRAM_BACKEND_LZ4 ZSWAP; do
    grep -Eq "^CONFIG_$feature=(y|m)$" "$2" || { echo "Missing CONFIG_$feature"; exit 1; }
done
if [[ $1 == true ]]; then
    grep -Fxq CONFIG_NR_CPUS=4 "$2"
    grep -Fxq CONFIG_CMA_SIZE_MBYTES=128 "$2"
    for feature in ARCH_GOOGLE ARCH_ASPEED PCI NUMA ATA BLK_DEV_NVME SCSI_QLA_FC \
        SATA_AHCI MEGARAID_SAS IXGBE DRM_PANTHOR DRM_PANFROST; do
        if grep -Eq "^CONFIG_$feature=(y|m)$" "$2"; then
            echo "Unexpected CONFIG_$feature in the board trim"
            exit 1
        fi
    done
fi
grep -E '^CONFIG_(NR_CPUS|CMA_SIZE_MBYTES|PSI|ZRAM|ZSWAP|DRM_LIMA)=' "$2"
echo 'PASS  required storage, display, networking and memory drivers'

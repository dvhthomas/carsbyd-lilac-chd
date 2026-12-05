#
# CarsByD Lilac (Electric SUV) — Physical Vehicle Target (Qualcomm SA8255P)
# Real hardware: Qualcomm SA8255P (Kryo Gen-6 ARM64, Adreno 663 GPU, Hexagon HTP v73 48 TOPS NPU)
#                + BlackBerry QNX Hypervisor (ASIL-B Safety Cluster domain)
#

$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, packages/services/Car/car_product/build/car_generic_system.mk)

PRODUCT_NAME := carsbyd_lilac_sa8255p
PRODUCT_DEVICE := lilac
PRODUCT_BRAND := CarsByD
PRODUCT_MODEL := Lilac EV SUV
PRODUCT_MANUFACTURER := CarsByD

# Product-partition apps & overlays (kept verbatim above Treble in CHD!)
PRODUCT_PACKAGES += \
    LilacClusterApp \
    LilacCockpitApp \
    LilacCarOverlay

# Multi-display occupant zone config (Display 0: Wide Cluster, Display 1: Center IVI)
PRODUCT_COPY_FILES += \
    device/carsbyd/lilac/config/car_occupant_zone.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/carsbyd/car_occupant_zone.xml \
    device/carsbyd/lilac/config/lilac_sdv_features.json:$(TARGET_COPY_OUT_PRODUCT)/etc/carsbyd/lilac_sdv_features.json

# Product-level properties (Treble-safe)
PRODUCT_PRODUCT_PROPERTIES += \
    ro.product.carsbyd.vehicle=lilac \
    ro.product.carsbyd.powertrain=bev \
    ro.product.carsbyd.target_soc=sa8255p \
    ro.product.carsbyd.target_gpu=adreno663 \
    ro.product.carsbyd.target_npu=hexagon_htp_v73 \
    persist.carsbyd.displaysafety.enabled=true

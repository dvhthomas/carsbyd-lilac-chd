#
# CarsByD Lilac — Cuttlefish Hybrid Device (CHD) Vendor-Only Target
# Replaces Qualcomm SA8255P BSP + QNX safety stubs with Cuttlefish vsoc + VirtIO + DisplaySafety stub
#

$(call inherit-product, device/google/cuttlefish/vsoc_x86_64/auto/aosp_cf.mk)

PRODUCT_NAME := cf_lilac_auto_vendor
PRODUCT_DEVICE := vsoc_x86_64_lilac
PRODUCT_BRAND := CarsByD
PRODUCT_MODEL := Lilac CHD (vsoc)

# Disable system/product builds — those come from carsbyd_lilac_sa8255p (--framework_target_files_zip)
PRODUCT_BUILD_SYSTEM_IMAGE := false
PRODUCT_BUILD_SYSTEM_OTHER_IMAGE := false
PRODUCT_BUILD_PRODUCT_IMAGE := false
PRODUCT_BUILD_SYSTEM_EXT_IMAGE := false
PRODUCT_BUILD_SUPER_PARTITION := false
TARGET_SKIP_OTA_PACKAGE := true

# Custom CarsByD AIDL stubs & VINTF manifest for CHD
PRODUCT_PACKAGES += \
    vendor.carsbyd.displaysafety-service.stub

DEVICE_MANIFEST_FILE += \
    device/carsbyd/chd/vintf/vendor.carsbyd.displaysafety.xml

# Custom CarsByD Lilac EV VHAL properties for FakeVehicleHardware / GRPCVehicleHardware
PRODUCT_COPY_FILES += \
    device/carsbyd/chd/vhal/lilac_ev_vhal.json:$(TARGET_COPY_OUT_VENDOR)/etc/automotive/vhaloverride/lilac_ev_vhal.json

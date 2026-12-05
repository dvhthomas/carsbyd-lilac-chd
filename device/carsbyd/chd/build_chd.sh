#!/usr/bin/env bash
set -euo pipefail

# Canonical Android 15+ Cuttlefish Hybrid Device (CHD) merge invocation
# Combines the CarsByD Lilac physical SA8255P framework target files with
# the Cuttlefish vsoc vendor target files across the Project Treble seam.

FRAMEWORK_ZIP="${1:?Usage: $0 <lilac_framework_target_files.zip> <cf_vendor_target_files.zip> <otatools.zip> <output_dir>}"
VENDOR_ZIP="${2:?Missing vendor target_files zip}"
OTATOOLS_ZIP="${3:?Missing otatools.zip}"
OUTPUT_DIR="${4:?Missing output directory}"

python3 tools/treble/cuttlefish/build_cf_hybrid_device.py \
  --framework_target_files_zip "${FRAMEWORK_ZIP}" \
  --vendor_target_files_zip "${VENDOR_ZIP}" \
  --otatools_zip "${OTATOOLS_ZIP}" \
  --target chd_carsbyd_lilac \
  --output_dir "${OUTPUT_DIR}"

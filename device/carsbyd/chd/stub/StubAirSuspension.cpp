// Auto-generated CHD AIDL stub for Lilac Active Air Suspension (vendor.carsbyd.airsuspension.IAirSuspension)
#include <aidl/vendor/carsbyd/airsuspension/BnAirSuspension.h>
#include <android-base/logging.h>
#include <android/binder_manager.h>
#include <android/binder_process.h>
#include <mutex>
#include <string>

namespace aidl::vendor::carsbyd::airsuspension {

class StubAirSuspension : public BnAirSuspension {
 public:
  ndk::ScopedAStatus getStatus(FeatureStatus* out) override {
    std::lock_guard<std::mutex> lock(mu_);
    out->mode = mode_;
    out->metricValue = metric_;
    out->healthy = true;
    out->activeBackend = "CHD_STUB_VSOC (replaces SA8255P CAN-FD Air Suspension ECU + 4x Height Sensors)";
    return ndk::ScopedAStatus::ok();
  }

  ndk::ScopedAStatus setMode(const std::string& mode) override {
    std::lock_guard<std::mutex> lock(mu_);
    mode_ = mode;
    LOG(INFO) << "IAirSuspension CHD stub mode -> " << mode_;
    return ndk::ScopedAStatus::ok();
  }

 private:
  std::mutex mu_;
  std::string mode_ = "STANDARD";
  int32_t metric_ = 0;
};

}  // namespace aidl::vendor::carsbyd::airsuspension

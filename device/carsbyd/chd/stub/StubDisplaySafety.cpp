#include <aidl/vendor/carsbyd/displaysafety/BnDisplaySafety.h>
#include <android-base/logging.h>
#include <android/binder_manager.h>
#include <android/binder_process.h>
#include <atomic>
#include <cstdint>

namespace aidl::vendor::carsbyd::displaysafety {

/**
 * Cuttlefish Hybrid Device (CHD) stub implementation of IDisplaySafety.
 * On real SA8255P hardware, this service bridges to the QNX ASIL-B Safety Domain.
 * On CHD (vsoc), it tracks cluster frame CRCs and exposes test fault injection.
 */
class StubDisplaySafety : public BnDisplaySafety {
 public:
  ndk::ScopedAStatus getSafetySnapshot(SafetySnapshot* out) override {
    out->state = state_.load();
    out->heartbeatSeq = ++heartbeat_;
    out->crc32 = last_crc_.load();
    out->absFault = (state_.load() == STATE_DEGRADED);
    out->airbagFault = false;
    out->evHvFault = (state_.load() == STATE_WATCHDOG_FAULT);
    out->frontCamSafetyOverlayActive = front_cam_active_.load();
    out->activeBackend = "CHD_STUB_VSOC (replaces QNX_ASIL_B_SA8255P)";
    return ndk::ScopedAStatus::ok();
  }

  ndk::ScopedAStatus reportClusterFrameCrc(int32_t displayId, int32_t frameCrc32) override {
    last_crc_.store(frameCrc32);
    LOG(VERBOSE) << "DisplaySafety CHD stub: display=" << displayId
                 << " frameCRC=0x" << std::hex << frameCrc32;
    return ndk::ScopedAStatus::ok();
  }

  ndk::ScopedAStatus injectFaultForTest(int32_t faultCode) override {
    state_.store(faultCode);
    LOG(WARNING) << "DisplaySafety CHD stub: injected fault state=" << faultCode;
    return ndk::ScopedAStatus::ok();
  }

 private:
  std::atomic<int32_t> state_{STATE_SAFE};
  std::atomic<int64_t> heartbeat_{0};
  std::atomic<int32_t> last_crc_{0x4C494C43};  // "LILC"
  std::atomic<bool> front_cam_active_{false};
};

}  // namespace aidl::vendor::carsbyd::displaysafety

int main() {
  ABinderProcess_setThreadPoolMaxThreadCount(2);
  auto service = ndk::SharedRefBase::make<
      aidl::vendor::carsbyd::displaysafety::StubDisplaySafety>();
  const std::string instance =
      std::string(aidl::vendor::carsbyd::displaysafety::IDisplaySafety::descriptor) +
      "/default";
  binder_status_t status =
      AServiceManager_addService(service->asBinder().get(), instance.c_str());
  CHECK_EQ(status, STATUS_OK);
  ABinderProcess_joinThreadPool();
  return 0;
}

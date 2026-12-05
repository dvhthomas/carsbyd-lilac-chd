package vendor.carsbyd.displaysafety;

/**
 * CarsByD DisplaySafety AIDL HAL Contract (Treble Boundary)
 *
 * On physical Qualcomm SA8255P + QNX Hypervisor:
 *   Implemented by the QNX Safety Domain bridge to verify ASIL-B tell-tale
 *   display CRC, heartbeat watchdogs, and hardware overlay compositing.
 *
 * On Cuttlefish Hybrid Device (CHD):
 *   Implemented by vendor.carsbyd.displaysafety-service.stub backed by the
 *   host-side fake-vehicle simulator over virtio-vsock.
 */
@VintfStability
interface IDisplaySafety {
    const int STATE_SAFE = 0;
    const int STATE_DEGRADED = 1;
    const int STATE_WATCHDOG_FAULT = 2;

    parcelable SafetySnapshot {
        int state;
        long heartbeatSeq;
        int crc32;
        boolean absFault;
        boolean airbagFault;
        boolean evHvFault;
        boolean frontCamSafetyOverlayActive;
        String activeBackend; // "QNX_ASIL_B_SA8255P" or "CHD_STUB_VSOC"
    }

    SafetySnapshot getSafetySnapshot();
    void reportClusterFrameCrc(int displayId, int frameCrc32);
    void injectFaultForTest(int faultCode);
}

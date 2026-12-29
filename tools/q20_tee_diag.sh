#!/system/bin/sh
# Run with adb shell sh < tools/q20_tee_diag.sh, or feed archived logs to sh ... --logs.
# Never emit raw log messages, device identifiers, authentication data or key blobs.
set -eu

summarize_tee() {
    awk '
    /TKCore:license_init:.*VERIFY_STATE: [0-9]+ TRIAL_STATE: [0-9]+/ {
        match($0, /VERIFY_STATE: [0-9]+ TRIAL_STATE: [0-9]+/)
        states[substr($0, RSTART, RLENGTH)]++
    }
    /TKCore:tee_ta_invoke_command:.*TrustKernel OS running on un-verified devices/ { denied++ }
    /TKCore:tee_rpmb_init:.*Failed to verify RPMB key/ { rpmb++ }
    /TKCore:license_init:.*Invalid external cert/ { cert++ }
    /KEYMASTER:TA_InvokeCommandEntryPoint:.*get_hmac_sharing_param/ { hmac++ }
    /KeymasterHAL:.*Invoke command failed with 0xffff000f, orig 0x00000003/ { security++ }
    /GatekeeperHAL: Open session successfully/ { opened++ }
    /vold *:.*generateKey returned service specific error: -49/ { km49++ }
    /avc: *denied/ && /scontext=u:r:(tee|hal_gatekeeper_default|hal_keymaster_default):/ && !/tcontext=u:object_r:sysfs_mm:/ { avc++ }
    END {
        for (state in states) print state, "records=" states[state]
        printf "TEE rejection=%d  RPMB verify error=%d  external cert error=%d\n", denied, rpmb, cert
        printf "Keymaster HMAC requests=%d  TEE security errors=%d  vold generateKey -49=%d\n", hmac, security, km49
        printf "Gatekeeper session opens=%d  relevant AVCs excluding sysfs_mm=%d\n", opened, avc
    }'
}

if [ "${1-}" = --logs ]; then
    summarize_tee
    exit
fi
for prop in ro.boot.slot_suffix ro.bootmode ro.gsid.image_running ro.boot.verifiedbootstate \
    ro.build.version.security_patch ro.vendor.build.security_patch ro.hardware.gatekeeper \
    vendor.trustkernel.ready init.svc.teed init.svc.vendor.keymaster-4-0-trustkernel \
    init.svc.vendor.gatekeeper-1-0 init.svc.q20-dsu-keymint init.svc.q20-keymint \
    init.svc.q20-teed init.svc.q20-gatekeeper init.svc.keystore2 ro.crypto.state ro.crypto.type; do
    printf '%s=%s\n' "$prop" "$(getprop "$prop")"
done
getenforce
# Missing or restricted logs are not evidence of a working TEE.
{ dmesg || echo 'dmesg unavailable' >&2
  logcat -b all -d || echo 'logcat unavailable' >&2
} | summarize_tee

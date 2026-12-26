// Q20 D12 Power::setBoost, AArch64. Replace the initial diagnostic log
// and type dispatch; keep both original per-type logs and vendor calls.
// w21 = Boost, w20 = durationMs. x8 is the indirect ScopedAStatus result.
.text
start:
    mov x19, x8
    cbz w21, interaction
    cmp w21, #1
    b.eq other
    b done
interaction:
    // A cancellation must not start or renew a lock. Previous finite
    // requests expire on the MTK timer without a process-wide release.
    tbnz w20, #31, done
    mov w9, #150
    sub w10, w20, #1
    cmp w10, w9
    csel w20, w20, w9, lo  // preserve 1..150, map 0 and longer to 150
    b touch
    // Existing code, labels only. No bytes from here are installed.
    .org 0x23d8 - 0x23a0
other:
    .org 0x23e4 - 0x23a0
touch:
    .org 0x241c - 0x23a0
done:

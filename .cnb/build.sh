#!/usr/bin/env bash
set -euo pipefail
umask 022
: "${CNB_TOKEN:?}" "${Q20_RUN:?}" "${CNB_COMMIT:?}"
[[ $CNB_REPO_SLUG == unDefFtr/android-device-huaruian-q20 && $CNB_BRANCH == lineage-23.2 ]]
[[ $(git rev-parse HEAD) == "$CNB_COMMIT" ]]
site=$PWD/.cnb
root=$PWD/bench
export Q20_TOP=$root/los HOME=$root/home GIT_CONFIG_GLOBAL=$root/home/.gitconfig
export LC_ALL=C TZ=UTC GIT_TERMINAL_PROMPT=0 GIT_CEILING_DIRECTORIES=$root
export PYTHONUNBUFFERED=1 USE_CCACHE=0 JOBS=40 NINJA_HIGHMEM_NUM_JOBS=5 DEBIAN_FRONTEND=noninteractive
# Do not run a cold network checkout on a large build worker.
if [[ ! -f $Q20_TOP/.repo/q20-verified ]]; then echo Q20_CACHE_SKIPPED; exit 0; fi
token=$CNB_TOKEN
unset CNB_TOKEN CNB_PWD CNB_TOKEN_USER_NAME CNB_DOCKER_PASSWORD TWINE_PASSWORD
assets() { CNB_TOKEN="$token" python3 "$site/assets.py" "$@"; }
assets check
trap 'echo "Q20_FAILURE line=$LINENO elapsed=$SECONDS"; df -h .; exit 1' ERR
mkdir -p "$HOME"
metrics=$root/metrics.txt
bash "$site/sources.sh" | tee "$metrics"
[[ ! -e $Q20_TOP/out && -f $Q20_TOP/device/huaruian/q20/release/build_d14s.sh ]]
cd "$root"
# The checkout is shallow and standalone. Only the target ARM64 WebView is shipped.
apt-get -o Acquire::Retries=3 install -y --no-install-recommends -qq bc binutils bison build-essential cpio e2fsprogs file flex gperf libelf-dev libncurses-dev libssl-dev libxml2-utils lz4 openssl patch rsync time unzip xz-utils zip zlib1g-dev zstd libtinfo6 lzop >apt.log || { tail -20 apt.log; exit 1; }
python3 -m pip install --no-cache-dir --disable-pip-version-check 'protobuf==6.33.5' -q
python3 -c 'import google.protobuf; from hashlib import file_digest'
mkdir inputs
assets get inputs/stock-boot_a.img inputs/stock-dtbo_a.img inputs/stock-vendor_a.img
(cd inputs; sha256sum -c "$site/stock.sha256")
cd "$Q20_TOP"
export BUILD_USERNAME=builder USER=builder LOGNAME=builder
# dex2oat otherwise sizes every compiler pool from the host CPU count, not
# the container quota. Set only host parallelism in the disposable checkout.
printf '\nPRODUCT_DEX_PREOPT_DEFAULT_FLAGS += -j2\nPRODUCT_DEX_PREOPT_BOOT_FLAGS += -j6\n' >> device/huaruian/q20/lineage_q20.mk
echo "Q20_BUILD dex2oat=-j2 boot=-j6 host_cpus=$(getconf _NPROCESSORS_CONF)" | tee -a "$metrics"
echo "Q20_START source=$CNB_COMMIT jobs=$JOBS prep=$SECONDS" | tee -a "$metrics"
for f in /sys/fs/cgroup/{memory/memory.limit_in_bytes,cpu/cpu.cfs_quota_us,pids/pids.max,memory.max,cpu.max,pids.max}; do
    if [[ -r $f ]]; then echo "$f $(cat "$f")" |tee -a "$metrics"; fi
done
progress() {
    while sleep 120; do
        echo "Q20_NINJA elapsed=$SECONDS $(tail -c 4096 "$root/build.log" | grep -E '^\[ *[0-9]+%' | tail -1 |cut -c1-165 || true)"
        df -h . |tail -1
    done
}
progress &
progress_pid=$!
trap 'kill "$progress_pid" 2>/dev/null || true' EXIT
rc=0
/usr/bin/time -f 'Q20_BUILD seconds=%e user=%U system=%S max_rss_KiB=%M' -o "$root/time.txt" \
    bash device/huaruian/q20/release/build_d14s.sh "$root/inputs/stock-boot_a.img" \
    "$root/inputs/stock-dtbo_a.img" "$root/inputs/stock-vendor_a.img" "$root/release" \
    >"$root/build.log" 2>&1 || rc=$?
kill "$progress_pid" 2>/dev/null || true
trap - EXIT
cat "$root/time.txt" | tee -a "$metrics"
if ((rc)); then
    grep -m8 -A4 -E '^FAILED:|(^|[[:space:]])error:|^fatal:|Error: |^ninja: build stopped|pthread_create|Resource temporarily unavailable|Check failed:' "$root/build.log" |cut -c1-380 || true
    for f in /sys/fs/cgroup/{pids/pids.events,pids.events,memory/memory.failcnt,memory.events}; do
        if [[ -r $f ]]; then echo "$f $(cat "$f")"; fi
    done
    tail -32 "$root/build.log" |cut -c1-350
    exit "$rc"
fi
grep -E 'build completed successfully|PASS boot|^COMPATIBLE|signature VERIFIED|^Verified seven' "$root/build.log" | tee -a "$metrics"
grep -E '"(BootFlags|PreoptFlags)"' out/soong/dexpreopt-lineage_q20.config |tee -a "$metrics"
python3 - "$site/../platform/lineage.locked.xml" out/target/product/q20/product/etc/build-manifest.xml <<'PY'
import sys, xml.etree.ElementTree as ET
def projects(path):
    return sorted((e.get('path',e.get('name')),e.get('revision')) for e in ET.parse(path).findall('project'))
if projects(sys.argv[1]) != projects(sys.argv[2]):
    raise SystemExit('Packaged manifest mismatch')
print('Q20_LOCKED product manifest matches all source revisions')
PY
for f in /sys/fs/cgroup/{memory/memory.max_usage_in_bytes,memory/memory.failcnt,memory.peak,memory.events}; do
    if [[ -r $f ]]; then echo "$f $(cat "$f")"|tee -a "$metrics"; fi
done
du -sB1 out .repo . |tee -a "$metrics"
cd "$root/release"
sha256sum -c SHA256SUMS
cat SHA256SUMS >> "$metrics"
assets put SHA256SUMS Q20-D14-S-AB-OTA.zip "$metrics"
echo "Q20_SUCCESS elapsed=$SECONDS"

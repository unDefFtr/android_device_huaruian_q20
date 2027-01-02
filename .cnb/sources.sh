#!/usr/bin/env bash
# Use a fresh checkout and cache only the manifest's Git objects and metadata.
set -euo pipefail
site=$PWD/.cnb
root=$PWD/bench
export LC_ALL=C TZ=UTC GIT_TERMINAL_PROMPT=0 GIT_CEILING_DIRECTORIES=$root
export HOME=$root/home GIT_CONFIG_GLOBAL=$root/home/.gitconfig
unset CNB_TOKEN CNB_PWD CNB_TOKEN_USER_NAME CNB_DOCKER_PASSWORD TWINE_PASSWORD
[[ $(git rev-parse HEAD) == "${CNB_COMMIT:?}" ]]
lock=$PWD/platform/lineage.locked.xml
locksha=23034b4daf763d7aa613457cde1d4880db98a7dd55aa4cd85c79df22ac478ddb
top=$root/los
flags=(-j6 --jobs-checkout=3)
init=(--git-lfs)
meta=$top/.repo
mkdir -p "$HOME" "$top"
cd "$root"
[[ ! -e $top/out && ! -e $top/build ]]
echo "$locksha  $lock" | sha256sum -c -
if [[ -f $meta/q20-verified ]]; then
    [[ $(cat "$meta/q20-verified") == "$locksha" ]]
    echo Q20_CACHE_HIT
else
    echo Q20_CACHE_MISS
fi
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=3 update -qq
apt-get -o Acquire::Retries=3 install -y --no-install-recommends -qq git-lfs >apt-lfs.log
git lfs install --skip-repo
git config --global user.name 'Q20 CI'
git config --global user.email 'ci@localhost'
git config --global http.version HTTP/1.1
if [[ ! -e $meta/repo ]]; then
    git clone -q --depth=1 -b v2.73 https://gerrit.googlesource.com/git-repo "$meta/repo"
fi
[[ $(git -C "$meta/repo" rev-parse HEAD) == d7c431b9968d928373fe9b463a51d304d3b2c48a ]]
if [[ ! -e $meta/manifests/default.xml ]]; then
    (cd "$top"; .repo/repo/repo init --standalone-manifest --depth=1 -u "file://$lock" "${init[@]}")
fi
cmp "$meta/manifests/default.xml" "$lock"
cp "$GIT_CONFIG_GLOBAL" "$HOME/origin.gitconfig"
python3 "$site/route.py" "$lock" "$site/google-only.txt"
start=$SECONDS
sync_tree() {
    (cd "$top"; .repo/repo/repo sync "${flags[@]}" -c --no-tags --no-clone-bundle \
        --retry-fetches=2 --no-manifest-update --optimized-fetch)
}
if ! sync_tree >sync.log 2>&1; then
    tail -20 sync.log
    echo Q20_ORIGIN_FALLBACK
    mv "$HOME/origin.gitconfig" "$GIT_CONFIG_GLOBAL"
    sync_tree
fi
echo "Q20_TIME sync $((SECONDS-start))"
python3 "$site/locked.py" "$lock" "$top" 1165
web=$top/external/chromium-webview/prebuilt/arm64
if [[ $(stat -c %s "$web/webview.apk") -lt 1024 ]]; then git -C "$web" lfs pull --include webview.apk; fi
echo "94f90645e2067a893e7fa8e4ba9af9db952d87d93a4aac379c58ede83d62f1bd  $web/webview.apk" | sha256sum -c -
# Export tracked files only. Never copy the surrounding workspace, .git credentials or inputs.
mkdir -p "$top/device/huaruian/q20"
git -C "$site/.." archive "$CNB_COMMIT" | tar -x -C "$top/device/huaruian/q20"
echo "$locksha" > "$meta/q20-verified"
echo "Q20_SOURCES_READY seconds=$SECONDS"

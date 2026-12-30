#!/usr/bin/env bash
# Only for the ephemeral GitHub-hosted Linux ARM64 builder.
set -euo pipefail
if [[ ${GITHUB_ACTIONS:-} != true || ${RUNNER_ENVIRONMENT:-} != github-hosted ||
      ${GITHUB_EVENT_NAME:-} != workflow_dispatch || ${RUNNER_ARCH:-} != ARM64 ||
      ${RUNNER_OS:-} != Linux ]]; then
    echo 'Use the EAIDK-310 Run workflow form on GitHub.' >&2
    exit 1
fi
cd "$GITHUB_WORKSPACE"
# shellcheck source=ci/upstream.env
source ci/upstream.env
case "$DISTRO" in
    ubuntu) suite=resolute; version=26.04; title='Ubuntu 26.04 LTS' ;;
    debian) suite=trixie; version=13; title='Debian 13' ;;
    *) exit 2 ;;
esac
[[ "$KERNEL" =~ ^v7\.4(\.[1-9][0-9]{0,2})?$ ]] || { echo 'Expected v7.4 or v7.4.x'; exit 2; }
[[ "$JOBS" =~ ^[234]$ && "$COMPRESSION" =~ ^(xz|gz)$ ]] || exit 2
case "$EDITION" in
    lite) [[ "$IMAGE_SIZE" =~ ^[234]G$ ]] || exit 2 ;;
    desktop) [[ "$IMAGE_SIZE" =~ ^[456]G$ ]] || exit 2 ;;
    *) exit 2 ;;
esac
overlay="$GITHUB_WORKSPACE/$DISTRO/$version"
recipe="eaidk-310/$suite"
lock="$overlay/recipes/$recipe.lock"
work="$RUNNER_TEMP/eaidk-310"
builder="$work/boot2deb"
tool="$work/bin/boot2deb"
patches="$work/patches"
artifacts="$builder/build/$recipe/artifacts"
base="eaidk-310-$suite"
stem="eaidk-310-$DISTRO-$version-$EDITION-arm64-linux-$KERNEL"
export CARGO_BUILD_JOBS="$JOBS" GIT_TERMINAL_PROMPT=0
export GIT_COMMITTER_NAME='EAIDK-310 image builder' GIT_COMMITTER_EMAIL='builder@localhost'

fetch_revision() {
    local repo=$1 rev=$2 dir=$3
    git init --quiet "$dir"
    git -C "$dir" remote add origin "https://github.com/$repo.git"
    git -C "$dir" fetch --no-tags --depth=1 origin "$rev"
    git -C "$dir" checkout --quiet --detach FETCH_HEAD
    [[ "$(git -C "$dir" rev-parse HEAD)" == "$rev" ]]
}

b2d() {
    "$tool" --root "$builder" --overlay "$GITHUB_WORKSPACE/board" \
        --overlay "$GITHUB_WORKSPACE/profiles/$EDITION" --overlay "$overlay" "$@"
}

prepare() {
    df -h "$RUNNER_TEMP"
    sudo apt-get update -qq
    sudo apt-get install -y --no-install-recommends build-essential git uidmap e2fsprogs xz-utils
    # The GitHub runner is a fresh VM. Allocate subordinate IDs only if missing.
    if ! grep -q "^$(id -un):" /etc/subuid; then
        first=$(awk -F: 'BEGIN {n=100000} $2+$3>n {n=$2+$3} END {print n}' /etc/subuid)
        sudo usermod --add-subuids "$first-$((first+65535))" "$(id -un)"
    fi
    if ! grep -q "^$(id -un):" /etc/subgid; then
        first=$(awk -F: 'BEGIN {n=100000} $2+$3>n {n=$2+$3} END {print n}' /etc/subgid)
        sudo usermod --add-subgids "$first-$((first+65535))" "$(id -un)"
    fi
    mkdir -p "$work"
    fetch_revision gregordinary/boot2deb "$BUILDER_REV" "$builder"
    fetch_revision gregordinary/patches "$PATCHES_REV" "$patches"
    # Detect drift between the board reference in this repo and the locked sources.
    cmp "$builder/devices/eaidk-310/dts/rk3328-eaidk-310.dts" hardware/linux/rk3328-eaidk-310.dts
    cmp "$builder/fragments/soc/rk3328.config" hardware/linux/rk3328.config
    diff -r hardware/patches/rk3328 "$patches/rk3328"
    cmp "$patches/series/eaidk-310-loader.toml" hardware/patches/series/eaidk-310-loader.toml
    cmp "$patches/series/rk3328-fixes.toml" hardware/patches/series/rk3328-fixes.toml
    rustup toolchain install stable --profile minimal
    rustc +stable --version
    cargo +stable install --locked --root "$work" --path "$builder/crates/cli"
    # Ubuntu 24.04 restricts user namespaces. Grant them to this builder only.
    if [[ -r /proc/sys/kernel/apparmor_restrict_unprivileged_userns ]] &&
       [[ $(cat /proc/sys/kernel/apparmor_restrict_unprivileged_userns) == 1 ]]; then
        printf 'abi <abi/4.0>,\ninclude <tunables/global>\nprofile eaidk-builder "%s" flags=(unconfined) {\n  userns,\n}\n' "$tool" |
            sudo apparmor_parser -r
    fi
    "$tool" --version
}

resolve() {
    if [[ "$KERNEL" != v7.4 ]]; then
        # A point release must fit the pinned 7.4.y series. Only the runner's copy changes.
        b2d update "$recipe" --kernel-ref "$KERNEL" --uboot-ref v2026.10 --patches-path "$patches"
    fi
    grep -Fqx "ref = \"$KERNEL\"" "$lock"
    if [[ "$KERNEL" == v7.4 ]]; then
        grep -Fqx "commit = \"$KERNEL_REV\"" "$lock"
    fi
    for rev in "$UBOOT_REV" "$PATCHES_REV" "$RKBIN_REV"; do
        grep -Fqx "commit = \"$rev\"" "$lock"
    done
    b2d resolve "$recipe" --image-size "$IMAGE_SIZE"
    b2d doctor "$recipe" --image-size "$IMAGE_SIZE"
}

image() {
    local mirror=https://github.com/torvalds/linux.git
    if [[ "$KERNEL" != v7.4 ]]; then
        mirror=https://github.com/gregkh/linux.git
    fi
    b2d build "$recipe" --jobs "$JOBS" --layout combined \
        --image-size "$IMAGE_SIZE" --compress "$COMPRESSION" \
        --kernel-src "$mirror" --uboot-src https://github.com/u-boot/u-boot.git \
        --patches-path "$patches"
}

verify() {
    b2d verify-image "$recipe"
    local manifest="$artifacts/$base.rootfs.uapi16"
    local file
    test -s "$manifest"
    for file in usr/local/lib/eaidk-310/enroll.sh boot/extlinux/extlinux.conf rk3328-eaidk-310.dtb; do
        grep -Fq "$file" "$manifest" || { echo "Missing image file: $file"; exit 1; }
    done
    for file in bin/xfce4-session bin/epiphany bin/lightdm bin/Xorg bin/mousepad bin/xfce4-terminal; do
        if [[ "$EDITION" == desktop ]]; then
            grep -Fq "$file" "$manifest" || { echo "Desktop missing: $file"; exit 1; }
        elif grep -Fq "$file" "$manifest"; then
            echo "Unexpected GUI component in Lite: $file"
            exit 1
        fi
    done
    local disk="$artifacts/$base.img.$COMPRESSION"
    case "$COMPRESSION" in
        xz) xz -t "$disk" ;;
        gz) gzip -t "$disk" ;;
    esac
    # Releases accept individual assets strictly smaller than 2 GiB.
    (( $(stat -c %s "$disk") < 2147483648 ))
    mkdir out
    cp "$disk" "out/$stem.img.$COMPRESSION"
    cp "$artifacts/$base.provenance.toml" "out/$stem.provenance.toml"
    cp "$artifacts/$base.plan" "out/$stem.plan"
    cp "$lock" "out/$stem.lock"
    # No credentials, arbitrary directories, or unfiltered build logs are uploaded.
    cd out
    sha256sum ./*.img.* ./*.toml ./*.plan ./*.lock > "$stem.sha256"
    sha256sum -c "$stem.sha256"
    printf '**%s / %s** · Linux %s · %s · %s · %s jobs\n' \
        "$title" "$EDITION" "$KERNEL" "$IMAGE_SIZE" "$COMPRESSION" "$JOBS" >> "$GITHUB_STEP_SUMMARY"
}
case "${1:-}" in
    prepare) prepare ;;
    resolve) resolve ;;
    image) image ;;
    verify) verify ;;
    *) exit 2 ;;
esac

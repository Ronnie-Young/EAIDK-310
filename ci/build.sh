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
[[ "$KERNEL" =~ ^v7\.4(\.[1-9][0-9]{0,2})?$ ]] || { echo 'Expected v7.4 or v7.4.x'; exit 2; }
[[ "$JOBS" =~ ^[234]$ && "$COMPRESSION" =~ ^(xz|gz)$ ]] || exit 2
[[ "$EDITION" == lite || "$EDITION" == desktop ]] || exit 2
[[ "$TRIM_KERNEL" == true || "$TRIM_KERNEL" == false ]] || exit 2
work="$RUNNER_TEMP/eaidk-310"
builder="$work/boot2deb"
tool="$work/bin/boot2deb"
patches="$work/patches"
image_record="$GITHUB_WORKSPACE/board/devices/eaidk-310/overlay/etc/eaidk-release"
target() {
    case "$DISTRO" in
        ubuntu) suite=resolute; version=26.04; title='Ubuntu 26.04 LTS' ;;
        debian) suite=trixie; version=13; title='Debian 13' ;;
        *) exit 2 ;;
    esac
    overlay="$GITHUB_WORKSPACE/$DISTRO/$version"
    recipe="eaidk-310/$suite"
    lock="$overlay/recipes/$recipe.lock"
    artifacts="$builder/build/$recipe/artifacts"
    base="eaidk-310-$suite"
    image_version="$GITHUB_RUN_NUMBER.$GITHUB_RUN_ATTEMPT"
    stem="eaidk-310-build-$image_version-$DISTRO-$version-$EDITION-arm64-linux-$KERNEL"
}
target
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

# Keep run-specific data out of the shared kernel and U-Boot inputs. Stamp
# only this job's rootfs overlay before resolving and building the image.
image_release() {
    [[ $GITHUB_RUN_NUMBER =~ ^[1-9][0-9]*$ && $GITHUB_RUN_ATTEMPT =~ ^[1-9][0-9]*$ &&
       $GITHUB_RUN_ID =~ ^[1-9][0-9]*$ && $GITHUB_SHA =~ ^[0-9a-f]{40}$ ]] || return 1
    printf 'IMAGE_VERSION=%s\n' "$image_version"
    printf 'ID=%s\nVERSION_ID=%s\nVARIANT_ID=%s\n' "$DISTRO" "$version" "$EDITION"
    printf 'KERNEL=%s\nTRIM_KERNEL=%s\nGIT_COMMIT=%s\n' "$KERNEL" "$TRIM_KERNEL" "$GITHUB_SHA"
    printf 'BUILD_URL=%s/%s/actions/runs/%s\n' "$GITHUB_SERVER_URL" "$GITHUB_REPOSITORY" "$GITHUB_RUN_ID"
}

prepare() {
    df -h "$RUNNER_TEMP"
    sudo apt-get update -qq
    local -a runner_packages=(git uidmap e2fsprogs xz-utils jq)
    if [[ $1 == image ]]; then
        runner_packages+=(fdisk iproute2 openssh-client python3-pexpect device-tree-compiler u-boot-tools)
    fi
    sudo apt-get install -y --no-install-recommends "${runner_packages[@]}"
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
    git -C "$builder" apply --check "$GITHUB_WORKSPACE/ci/boot2deb-shared-host.patch"
    git -C "$builder" apply "$GITHUB_WORKSPACE/ci/boot2deb-shared-host.patch"
    # Detect drift between the board reference in this repo and the locked sources.
    cmp "$builder/devices/eaidk-310/dts/rk3328-eaidk-310.dts" hardware/linux/rk3328-eaidk-310.dts
    cmp "$builder/fragments/soc/rk3328.config" hardware/linux/rk3328.config
    # boot2deb includes the resulting Linux DTS in both lock and cache digests.
    git -C "$builder" apply "$GITHUB_WORKSPACE/hardware/linux/eaidk-310-board.patch"
    diff -r hardware/patches/rk3328 "$patches/rk3328"
    cmp "$patches/series/eaidk-310-loader.toml" hardware/patches/series/eaidk-310-loader.toml
    cmp "$patches/series/rk3328-fixes.toml" hardware/patches/series/rk3328-fixes.toml
    if [[ "$TRIM_KERNEL" == true ]]; then
        printf '\ndevice_config_fragments = ["device/eaidk-310"]\n' >> board/devices/eaidk-310.toml
        # Use a separate kernel package revision for the optional delta.
        sed -i -e '/^\[kernel\]$/,/^\[kernel\.patches\]$/ {
          s/^revision = 4$/revision = 5/
          s/^config_sha256 = .*/config_sha256 = "'"$TRIM_CONFIG_SHA256"'"/
        }' debian/13/recipes/eaidk-310/trixie.lock ubuntu/26.04/recipes/eaidk-310/resolute.lock
    fi
    if [[ "$1" == board ]]; then
        sudo apt-get install -y --no-install-recommends build-essential
        rustup toolchain install stable --profile minimal
        rustc +stable --version
        cargo +stable install --locked --root "$work" --path "$builder/crates/cli"
    else
        local bundle="$RUNNER_TEMP/shared/eaidk-board.tar"
        [[ "$BOARD_DIGEST" =~ ^[0-9a-f]{64}$ ]]
        printf '%s  %s\n' "$BOARD_DIGEST" "$bundle" | sha256sum --check -
        tar -xf "$bundle" -C "$work" --no-same-owner
        [[ "$(cat "$work/pins/revision")" == "$GITHUB_SHA" ]]
        python3 ci/board-patches.py "$patches" "$lock"
        if [[ "$KERNEL" == v7.4 ]]; then
            cmp "$work/pins/$suite.lock" "$lock"
        else
            cp "$work/pins/$suite.lock" "$lock"
        fi
    fi
    # Ubuntu 24.04 restricts user namespaces. Grant them to this builder only.
    if [[ -r /proc/sys/kernel/apparmor_restrict_unprivileged_userns ]] &&
       [[ $(cat /proc/sys/kernel/apparmor_restrict_unprivileged_userns) == 1 ]]; then
        printf 'abi <abi/4.0>,\ninclude <tunables/global>\nprofile eaidk-builder "%s" flags=(unconfined) {\n  userns,\n}\n' "$tool" |
            sudo apparmor_parser -r
    fi
    "$tool" --version
}

resolve() {
    grep -Fqx "ref = \"$KERNEL\"" "$lock"
    if [[ "$KERNEL" == v7.4 ]]; then
        grep -Fqx "commit = \"$KERNEL_REV\"" "$lock"
    fi
    for rev in "$UBOOT_REV" "$PATCHES_REV" "$RKBIN_REV"; do
        grep -Fqx "commit = \"$rev\"" "$lock"
    done
    b2d resolve "$recipe"
    b2d doctor "$recipe"
}

prepare_board() {
    prepare board
    mkdir -p "$work/pins"
    printf '%s\n' "$GITHUB_SHA" > "$work/pins/revision"
    for DISTRO in ubuntu debian; do
        target
        if [[ "$KERNEL" != v7.4 ]]; then
            b2d update "$recipe" --kernel-ref "$KERNEL" --uboot-ref v2026.10 --patches-path "$patches"
        fi
    done
    # Update needs a clean upstream checkout. Extend the series only afterwards.
    python3 ci/board-patches.py "$patches" debian/13/recipes/eaidk-310/trixie.lock \
        ubuntu/26.04/recipes/eaidk-310/resolute.lock
    for DISTRO in ubuntu debian; do
        target
        resolve
        cp "$lock" "$work/pins/$suite.lock"
    done
    python3 - "$work/pins" <<'PY'
import pathlib, sys, tomllib
pins = pathlib.Path(sys.argv[1])
def hardware(suite, distro):
    data = tomllib.loads((pins / f"{suite}.lock").read_text())
    fs = data.pop("rootfs")
    if (fs["suite"], fs["distro"]) != (suite, distro):
        sys.exit(f"Unexpected image suite or distro for {suite}")
    return data
if hardware("resolute", "ubuntu") != hardware("trixie", "debian"):
    sys.exit("Divergent hardware inputs. No shared build is possible.")
PY
}

board() {
    local mirror=https://github.com/torvalds/linux.git
    # A workflow cache prefix is only a candidate. Keep a single matching
    # package pair so the kernel check never sees an outdated .config too.
    if [[ -d $builder/cache/artifacts ]] && ! board_cache_matches; then
        echo 'Hardware inputs changed or cache incomplete. Building a fresh pair.'
        mv "$builder/cache/artifacts" "$work/unused-board-cache"
    fi
    if [[ "$KERNEL" != v7.4 ]]; then
        mirror=https://github.com/gregkh/linux.git
    fi
    b2d build "$recipe" --stage kernel --jobs "$JOBS" --kernel-src "$mirror" --patches-path "$patches"
    bash ci/check-kernel.sh "$TRIM_KERNEL" "$builder"/cache/artifacts/kernel/*/.config
    b2d build "$recipe" --stage uboot --jobs "$JOBS" \
        --uboot-src https://github.com/u-boot/u-boot.git --patches-path "$patches"
}

board_cache_matches() {
    local plan="$work/$DISTRO-$EDITION.json"
    b2d --json why-rebuild "$recipe" --patches-path "$patches" > "$plan" || return 1
    jq -c '.nodes[] | {node, artifact, keys}' "$plan" || return 1
    jq -e '([.nodes[].node] | sort) == ["kernel","uboot"] and
           all(.nodes[]; .artifact == "hit")' "$plan" >/dev/null
}

require_shared() {
    board_cache_matches || {
        echo "Missing shared board inputs for $DISTRO / $EDITION, refusing a second compile" >&2
        exit 1
    }
}

seal() {
    for DISTRO in debian ubuntu; do
        for EDITION in lite desktop; do
            target
            require_shared
        done
    done
    # Move only the executable, resolved locks and boot2deb's content-addressed
    # outputs. No credentials, distro roots, working trees or runner state.
    local bundle="$RUNNER_TEMP/eaidk-board.tar"
    tar -cf "$bundle" -C "$work" bin/boot2deb pins boot2deb/cache/artifacts
    local hash
    hash=$(sha256sum "$bundle" | cut -d' ' -f1)
    echo "digest=$hash" >> "$GITHUB_OUTPUT"
    echo "Shared Linux and U-Boot bundle · SHA-256 $hash" >> "$GITHUB_STEP_SUMMARY"
}

image() {
    # Full assembly keeps the normal upstream provenance and verify-image path.
    # If a restore fails, there are no kernel or U-Boot source checkouts in this
    # job. The local-only source paths deliberately cannot trigger a new clone.
    b2d build "$recipe" --jobs "$JOBS" --layout combined --compress "$COMPRESSION" \
        --kernel-src "$work/cache-only/linux" --uboot-src "$work/cache-only/u-boot" \
        --patches-path "$patches"
    python3 - "$artifacts/$base.provenance.toml" <<'PY'
import pathlib, sys, tomllib
record = tomllib.loads(pathlib.Path(sys.argv[1]).read_text())
hits = {n["step"] for n in record.get("restored_nodes", []) if n["outcome"] == "restored"}
if not {"kernel", "uboot"} <= hits:
    sys.exit("The image did not restore both hardware packages")
print("Verified complete restoration of Linux and U-Boot")
PY
}

verify() {
    b2d verify-image "$recipe"
    local manifest="$artifacts/$base.rootfs.uapi16"
    local file
    test -s "$manifest"
    for file in etc/ssh/sshd_config.d/50-eaidk-310.conf boot/extlinux/extlinux.conf rk3328-eaidk-310.dtb \
        usr/local/bin/install-system usr/local/bin/set-boot usr/local/lib/eaidk-310/storage.py \
        usr/local/bin/board-status etc/eaidk-release etc/profile.d/40-eaidk-310.sh usr/sbin/avahi-daemon \
        usr/local/lib/eaidk-310/lan-leds eaidk-lan-leds.service 85-eaidk-lan-leds.rules \
        etc/sudoers.d/zz-eaidk-terminal \
        usr/bin/rsync usr/bin/python3 usr/bin/unshare sbin/mkfs.fat boot/mk_extlinux \
        usr/lib/boot2deb/first-boot boot2deb-firstboot.service usr/sbin/boot2deb-install-to; do
        grep -Fq "$file" "$manifest" || { echo "Missing image file: $file"; exit 1; }
    done
    if grep -Fq 'bin/btop' "$manifest"; then
        echo 'Unexpected btop installation in the generic image'
        exit 1
    fi
    for file in bin/xfce4-session bin/epiphany bin/lightdm bin/Xorg bin/mousepad bin/xfce4-terminal; do
        if [[ "$EDITION" == desktop ]]; then
            grep -Fq "$file" "$manifest" || { echo "Desktop missing: $file"; exit 1; }
        elif grep -Fq "$file" "$manifest"; then
            echo "Unexpected GUI component in Lite: $file"
            exit 1
        fi
    done
    python3 -IB tests/first-login.py "$DISTRO" "$artifacts/$base.provenance.toml"
    # Test a disposable uncompressed copy. Only the original compressed file
    # can enter out/. The private mount and network vanish on namespace exit.
    local disk="$artifacts/$base.img.$COMPRESSION" bytes scratch
    scratch=$(mktemp -d "$RUNNER_TEMP/eaidk-login.XXXXXXXX")
    case "$COMPRESSION" in
        xz) xz -dc "$disk" > "$scratch/test.img" ;;
        gz) gzip -dc "$disk" > "$scratch/test.img" ;;
    esac
    python3 -IB tests/boot-order.py "$scratch/test.img"
    bytes=$(stat -c %s "$scratch/test.img")
    python3 - "$artifacts/$base.provenance.toml" "$bytes" <<'PY'
import pathlib, sys, tomllib
rule = tomllib.loads(pathlib.Path("board/base.toml").read_text())["image_size"]
image = tomllib.loads(pathlib.Path(sys.argv[1]).read_text())["image"]
if not rule.startswith("fit+") or image["image_size"] != rule:
    sys.exit("The image does not use the shared content-based size rule")
if image["image_bytes"] != int(sys.argv[2]) or image["image_bytes"] <= 0:
    sys.exit("Decompressed image length does not match the build record")
PY
    # Releases accept individual assets strictly smaller than 2 GiB.
    (( $(stat -c %s "$disk") < 2147483648 ))
    mkdir "$scratch/root"
    image_release > "$scratch/expected-release"
    sudo unshare --mount --net --pid --fork --kill-child --mount-proc --propagation private \
        bash tests/ssh-login.sh "$scratch" "$DISTRO" "$EDITION" "$(readlink /proc/self/ns/net)" \
        "$GITHUB_RUN_NUMBER.$GITHUB_RUN_ATTEMPT"
    rm -f -- "$scratch/test.img" "$scratch/expected-release"
    rmdir "$scratch/root" "$scratch"
    mkdir out
    cp "$disk" "out/$stem.img.$COMPRESSION"
    cp "$artifacts/$base.provenance.toml" "out/$stem.provenance.toml"
    cp "$artifacts/$base.plan" "out/$stem.plan"
    cp "$lock" "out/$stem.lock"
    cp "$image_record" "out/$stem.release"
    # No credentials, arbitrary directories, or unfiltered build logs are uploaded.
    cd out
    sha256sum ./*.img.* ./*.toml ./*.plan ./*.lock ./*.release > "$stem.sha256"
    sha256sum -c "$stem.sha256"
    printf '**%s / %s · #%s.%s** · Linux %s · %s bytes before expansion · %s · %s jobs\n' \
        "$title" "$EDITION" "$GITHUB_RUN_NUMBER" "$GITHUB_RUN_ATTEMPT" "$KERNEL" "$bytes" \
        "$COMPRESSION" "$JOBS" >> "$GITHUB_STEP_SUMMARY"
}
case "${1:-}" in
    prepare-board) prepare_board ;;
    board) board ;;
    seal) seal ;;
    prepare-image) prepare image; image_release > "$image_record"; resolve; require_shared ;;
    image) image ;;
    verify) verify ;;
    *) exit 2 ;;
esac

#!/usr/bin/env bash
# Only called by the GitHub-hosted ARM64 verify job, in new mount, PID and
# network namespaces. Never start sshd on the runner's network or on the board.
set -euo pipefail
[[ $# == 5 && $EUID == 0 && $$ == 1 && $(uname -m) == aarch64 ]]
[[ $4 =~ ^net:\[[0-9]+\]$ && $(readlink /proc/self/ns/net) != "$4" ]]
scratch=$1
account=$2
edition=$3
version=$5
root=$scratch/root
image=$scratch/test.img
[[ $account == ubuntu || $account == debian ]]
[[ $edition == desktop || $edition == lite ]]
[[ $scratch == */eaidk-login.???????? && -f $image && ! -L $image && -d $root && ! -L $root ]]

# The combined image's last partition is ext4. Never attach an existing disk.
offset=$(sfdisk --json "$image" | jq -er '
    .partitiontable | select(.unit == "sectors") |
    (.partitions | max_by(.start).start) * .sectorsize')
[[ $offset =~ ^[1-9][0-9]*$ ]]
mount -t ext4 -o "loop,offset=$offset" "$image" "$root"

# Inspect the Linux DTB selected by extlinux, independently of the U-Boot
# control DTB in the FIT. The two use opposite mmc0/mmc1 aliases.
bad_dtb() {
    echo "Unexpected Linux DTB ($fdt): $1" >&2
    exit 1
}
fdt=$(awk '$1 == "fdt" {print $2; exit}' "$root/boot/extlinux/extlinux.conf")
[[ $fdt =~ ^/boot/rk3328-eaidk-310\.dtb-[a-zA-Z0-9.+_-]+$ ]] || bad_dtb 'extlinux path'
dtb=$root$fdt
tf=$(fdtget "$dtb" /aliases mmc0)
emmc=$(fdtget "$dtb" /aliases mmc1)
sdio=$(fdtget "$dtb" /aliases mmc2)
[[ $tf == *@ff500000 && $emmc == *@ff520000 && $sdio == *@ff510000 ]] || bad_dtb 'MMC aliases'
[[ $(fdtget "$dtb" "$tf" status) == okay ]] || bad_dtb 'microSD disabled'
[[ $(fdtget -t u "$dtb" "$tf" max-frequency) == 25000000 ]] || bad_dtb 'microSD clock'
[[ $(fdtget -t u "$dtb" "$tf" bus-width) == 4 ]] || bad_dtb 'microSD width'
tf_properties=$(fdtget -p "$dtb" "$tf")
if grep -Eq '^(cap-sd-highspeed$|sd-uhs-)' <<<"$tf_properties"; then
    bad_dtb 'microSD high-speed mode'
fi
[[ $(fdtget -t u "$dtb" "$emmc" bus-width) == 8 ]] || bad_dtb 'eMMC width'
fdtget "$dtb" "$emmc" mmc-hs200-1_8v >/dev/null
fdtget "$dtb" "$sdio" cap-sd-highspeed >/dev/null
lan=$(fdtget "$dtb" /aliases ethernet0)
[[ $lan == *@ff550000 && $(fdtget "$dtb" "$lan" phy-mode) == rmii ]] || bad_dtb 'onboard Ethernet'
[[ $(fdtget -t x "$dtb" "$lan" tx_delay "$lan" rx_delay) == $'30\n10' ]] || bad_dtb 'GMAC defaults'
echo 'PASS Linux DTB: 4-bit 25 MHz microSD, eMMC HS200, SDIO high speed and RMII defaults'

[[ -f $root/etc/eaidk-release && ! -L $root/etc/eaidk-release ]]
cmp "$scratch/expected-release" "$root/etc/eaidk-release"
[[ -f $root/etc/ssh/sshd_config.d/50-eaidk-310.conf ]]
[[ ! -e $root/usr/local/lib/eaidk-310/enroll.sh ]]
[[ ! -e $root/etc/systemd/system/lightdm.service.d/20-console-enrollment.conf ]]
[[ ! -e $root/home/$account/.ssh/authorized_keys ]]
if compgen -G "$root/etc/ssh/ssh_host_*_key" >/dev/null; then
    echo 'Image already has SSH host keys' >&2
    exit 1
fi

# Only the isolated loopback interface and the devices needed for a PTY.
ip link set lo up
mount -t proc -o nosuid,nodev,noexec proc "$root/proc"
mount -t tmpfs tmpfs "$root/dev"
mount -t tmpfs tmpfs "$root/run"
for dev in null zero random urandom tty; do
    touch "$root/dev/$dev"
    mount --bind "/dev/$dev" "$root/dev/$dev"
done
mkdir -p "$root/dev/pts" "$root/run/sshd"
mount -t devpts -o newinstance,ptmxmode=0666,mode=0620,gid=5 devpts "$root/dev/pts"
ln -s pts/ptmx "$root/dev/ptmx"
ln -s /proc/self/fd "$root/dev/fd"
target() {
    env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C chroot "$root" "$@"
}

if [[ $edition == desktop ]]; then
    [[ $(target systemctl get-default) == graphical.target ]]
    grep -Fxq 'Wants=lightdm.service' "$root/etc/systemd/system/graphical.target.d/20-eaidk-310.conf"
    grep -Fxq 'greeter-session=lightdm-gtk-greeter' "$root/etc/lightdm/lightdm.conf.d/80-eaidk-310.conf"
    for stack in common-auth common-account common-password; do
        grep -Eq "^@include[[:space:]]+$stack([[:space:]]|$)" "$root/etc/pam.d/lightdm"
    done
    echo 'PASS graphical target, LightDM greeter and PAM configuration'
fi
target systemctl is-enabled --quiet ssh.service || target systemctl is-enabled --quiet ssh.socket
target systemctl is-enabled --quiet avahi-daemon.service
[[ -x $root/usr/local/lib/eaidk-310/lan-leds && -x $root/usr/local/bin/board-status ]]
target /usr/local/bin/board-status --version | grep -F "Image    #$version  |"
units=etc/systemd/system
wait_policy=chrony-wait.service.d/90-eaidk-310.conf
save_clock=eaidk-save-clock.service
if [[ $account == ubuntu ]]; then
    target test /usr/bin/sudo -ef /usr/bin/sudo.ws
    # Check the installed units, including the distribution and builder
    # dependencies that the EAIDK drop-in intentionally inherits.
    for file in "$wait_policy" "$save_clock"; do
        cmp "ubuntu/26.04/devices/eaidk-310/overlay/$units/$file" "$root/$units/$file"
    done
    [[ -L $root/$units/multi-user.target.wants/chrony-wait.service ]]
    grep -Fxq 'Before=time-sync.target' "$root/usr/lib/systemd/system/chrony-wait.service"
    grep -Fq 'waitsync 45 0.1 0.0 1' "$root/$units/chrony-wait.service.d/bounded.conf"
    grep -q '^_chrony:' "$root/etc/passwd"
    for program in chronyc timeout touch; do
        target test -x "/usr/bin/$program"
    done
    echo 'PASS Ubuntu background clock wait and synchronized clock snapshot'
else
    [[ ! -e $root/$units/$wait_policy && ! -e $root/$units/$save_clock ]]
fi
target visudo -cq
grep -Fxq 'Defaults !pwfeedback' "$root/etc/sudoers.d/zz-eaidk-terminal"
[[ $(stat -c %a "$root/etc/sudoers.d/zz-eaidk-terminal") == 440 ]]
target ssh-keygen -A
effective=$(target /usr/sbin/sshd -T)
for setting in 'usepam yes' 'passwordauthentication yes' 'permitemptypasswords no' 'permitrootlogin no'; do
    grep -Fxq "$setting" <<<"$effective" || { echo "Expected sshd setting: $setting" >&2; exit 1; }
done
# Pin the temporary host identity and accept connections only over loopback.
{ printf '[127.0.0.1]:2222 '; cat "$root/etc/ssh/ssh_host_ed25519_key.pub"; } > "$root/run/known_hosts"
target /usr/sbin/sshd -D -e -p 2222 -o ListenAddress=127.0.0.1 \
    -o HostKey=/etc/ssh/ssh_host_ed25519_key &
server=$!
for _ in {1..60}; do
    kill -0 "$server"
    if ss -H -lnt 'sport = :2222' | grep -Fq '127.0.0.1:2222'; then break; fi
    sleep 0.1
done

# Only the two freshly built demo accounts. Do not log the PTY, echo inputs
# on errors, or persist the test replacement password anywhere on the host.
/usr/bin/python3 -IB - "$account" "$root/run/known_hosts" "$version" <<'PY'
import pexpect
import secrets
import sys

user, hosts, version = sys.argv[1:]
args = ["-F", "/dev/null", "-tt", "-p", "2222", "-o", "StrictHostKeyChecking=yes",
        "-o", "UserKnownHostsFile=" + hosts, "-o", "PreferredAuthentications=password",
        "-o", "NumberOfPasswordPrompts=1", user + "@127.0.0.1", "id -un"]
replacement = "Test-" + secrets.token_hex(18) + "!7"


def login(first):
    step = "initial login" if first else "reconnect"
    # Reconnect without a remote command to exercise the interactive login profile.
    proc = pexpect.spawn("/usr/bin/ssh", args if first else args[:-1],
                         timeout=35, encoding="utf-8", echo=False)
    try:
        proc.expect(r"(?i)password:\s*$")
        proc.sendline(user if first else replacement)
        if first:
            for step, pattern, value in [
                ("current password", r"(?i)(?:current|old)\)?(?: unix)? password:\s*$", user),
                ("new password", r"(?i)new(?: unix)? password:\s*$", replacement),
                ("confirmation", r"(?i)(?:retype|repeat|confirm) new(?: unix)? password:\s*$", replacement),
            ]:
                proc.expect(pattern)
                proc.sendline(value)
        else:
            step = "interactive board summary"
            proc.expect_exact("EAIDK-310  |  ")
            proc.expect_exact("Image    #" + version + "  |")
            proc.expect_exact("Mounts   /boot ")
            # With PTY echo off, command output can start on the shell prompt's
            # line. Print our own line boundaries and match only the result.
            step = "account identity"
            proc.sendline(r'''printf '\nEAIDK_USER=%s\n' "$(id -un)"''')
            proc.expect(r"\nEAIDK_USER=([^\r\n]*)\r*\n")
            if proc.match.group(1) != user:
                raise SystemExit("SSH reconnected as the wrong account")
            step = "traditional sudo prompt"
            proc.sendline(r'''LC_ALL=C sudo -k -v; printf '\nEAIDK_SUDO=%s\n' "$?"''')
            proc.expect_exact("[sudo] password for " + user + ":")
            step = "sudo validation"
            proc.sendline(replacement)
            proc.expect(r"\nEAIDK_SUDO=([0-9]+)\r*\n")
            if "*" in proc.before or replacement in proc.before:
                raise SystemExit("Unexpected feedback while typing the sudo password")
            if proc.match.group(1) != "0":
                raise SystemExit("sudo did not accept the new password")
            proc.sendline("exit")
        # A forced password change can close the first connection.
        step = "disconnect"
        proc.expect(pexpect.EOF)
    except (pexpect.TIMEOUT, pexpect.EOF):
        raise SystemExit("Isolated SSH check failed during " + step) from None
    finally:
        proc.close()
    if not first and proc.exitstatus != 0:
        raise SystemExit("The SSH session after changing the password did not exit cleanly")


login(True)
login(False)
print("PASS isolated SSH, mandatory password change, interactive status and sudo as " + user)
PY
# The PID namespace is torn down on exit, including the test server and any children.

#!/usr/bin/env bash
# Only called by the GitHub-hosted ARM64 verify job, in new mount, PID and
# network namespaces. Never start sshd on the runner's network or on the board.
set -euo pipefail
[[ $# == 4 && $EUID == 0 && $$ == 1 && $(uname -m) == aarch64 ]]
[[ $4 =~ ^net:\[[0-9]+\]$ && $(readlink /proc/self/ns/net) != "$4" ]]
scratch=$1
account=$2
edition=$3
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
/usr/bin/python3 -IB - "$account" "$root/run/known_hosts" <<'PY'
import pexpect
import secrets
import sys

user, hosts = sys.argv[1:]
args = ["-F", "/dev/null", "-tt", "-p", "2222", "-o", "StrictHostKeyChecking=yes",
        "-o", "UserKnownHostsFile=" + hosts, "-o", "PreferredAuthentications=password",
        "-o", "NumberOfPasswordPrompts=1", user + "@127.0.0.1", "id -un"]
replacement = "Test-" + secrets.token_hex(18) + "!7"


def login(first):
    step = "initial login" if first else "reconnect"
    proc = pexpect.spawn("/usr/bin/ssh", args, timeout=35, encoding="utf-8", echo=False)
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
            step = "account identity"
            proc.expect(r"(?m)^" + user + r"\r*$")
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
print("PASS private loopback SSH, mandatory password change and reconnect as " + user)
PY
# The PID namespace is torn down on exit, including the test server and any children.

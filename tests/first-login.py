"""Check only the two public, disposable first-login accounts in this repository."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[1]
DISTROS = {"ubuntu": "26.04", "debian": "13"}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def read(path):
    return tomllib.loads(path.read_text(encoding="utf-8"))


def policy(distro):
    config = read(ROOT / "board/base.toml") | read(ROOT / distro / DISTROS[distro] / "base.toml")
    require(config["first_boot_password"] == "supplied", "Unexpected random password policy")
    require(config["first_boot_password_expire"] is True, "First login must require a change")
    require(config["sudo"] == "password", "sudo must require authentication")
    require(config["ssh_authorized_keys"] == [], "Never bake personal keys into public images")
    # Match the public username/password printed in README and the release notes.
    public_hash = subprocess.check_output(
        ["openssl", "passwd", "-6", "-salt", f"eaidk310{distro}", "-stdin"],
        input=f"{distro}\n", text=True,
    ).strip()
    require(config["first_boot_password_hash"] == public_hash, f"Wrong starter password for {distro}")
    return {
        "user": distro,
        "password_source": "supplied",
        "hash_fingerprint": "sha256:" + hashlib.sha256(public_hash.encode()).hexdigest()[:16],
        "expires": True,
        "sudo": "password",
        "authorized_keys": [],
    }


def check_source():
    common = ROOT / "board/devices/eaidk-310/overlay"
    desktop = ROOT / "profiles/desktop/devices/eaidk-310/overlay"
    for base in (common, desktop):
        for old in ("enroll.sh", "20-console-enrollment.conf"):
            require(not list(base.rglob(old)), f"Obsolete console setup file {old}")
        for unit in (base / "etc/systemd/system").rglob("*.conf"):
            contents = unit.read_text()
            require("password-set" not in contents and "enroll.sh" not in contents, f"Old gate in {unit}")
    ssh = common / "etc/ssh/sshd_config.d/50-eaidk-310.conf"
    settings = dict(line.split() for line in ssh.read_text().splitlines()
                    if line.strip() and not line.lstrip().startswith("#"))
    for key, value in {"PasswordAuthentication": "yes", "UsePAM": "yes", "PermitRootLogin": "no",
                       "PermitEmptyPasswords": "no"}.items():
        require(settings[key] == value, f"Unexpected SSH policy for {key}")
    lightdm = desktop / "etc/lightdm/lightdm.conf.d/80-eaidk-310.conf"
    require("greeter-session=lightdm-gtk-greeter" in lightdm.read_text().splitlines(),
            "Desktop needs its graphical login screen")
    for distro in DISTROS:
        policy(distro)
        print(f"PASS {distro} public first-login policy")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        check_source()
    elif len(sys.argv) == 3 and sys.argv[1] in DISTROS:
        # The pinned boot2deb writes this redacted record after resolving all overlays.
        record = read(Path(sys.argv[2]))["credentials"]
        for field, expected in policy(sys.argv[1]).items():
            require(record.get(field) == expected, f"Incorrect built account setting: {field}")
        print("PASS assembled image uses the intended expiring account and sudo policy")
    else:
        raise SystemExit("Usage: first-login.py [ubuntu|debian IMAGE.provenance.toml]")

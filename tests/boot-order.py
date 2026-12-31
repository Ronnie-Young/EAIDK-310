"""Check the TF/eMMC boot order in the board patch and optionally a packaged image."""
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
# U-Boot numbers these controllers in the opposite order to the Linux DT.
PREBOOT = ("if test -e mmc 1:1 /RESCUE.TF; then setenv boot_targets mmc1 mmc0; "
           "elif test -e mmc 0:1 /EMMC.PRI; then setenv boot_targets mmc0 mmc1; "
           "else setenv boot_targets mmc1 mmc0; fi")
BOOTCMD = "bootflow scan -lb"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def check_image(image, folder):
    require(image.is_file() and not image.is_symlink(), "Expected a regular image")
    fit = folder / "u-boot.itb"
    with image.open("rb") as stream:
        stream.seek(8 * 1024**2)
        fit.write_bytes(stream.read(7 * 1024**2))
    images = run("fdtget", "-l", fit, "/images").splitlines()
    default = run("fdtget", fit, "/configurations", "default")
    dt = run("fdtget", fit, "/configurations/" + default, "fdt")
    # Check the actual control DTB in the FIT, independent of the Linux DTB.
    binary, control = folder / "u-boot.bin", folder / "control.dtb"
    for node, output in (("u-boot", binary), (dt, control)):
        require(node in images and run("fdtget", fit, "/images/" + node, "compression") == "none",
                f"Missing or compressed FIT node {node}")
        run("dumpimage", "-T", "flat_dt", "-p", str(images.index(node)), "-o", output, fit)
    for alias, address in (("mmc0", "ff520000"), ("mmc1", "ff500000")):
        path = run("fdtget", control, "/aliases", alias)
        require(path.endswith("@" + address), f"Unexpected U-Boot {alias} controller {path}")
    data = binary.read_bytes()
    for entry in ("preboot=" + PREBOOT, "bootcmd=" + BOOTCMD):
        require(entry.encode() + b"\0" in data, f"Missing U-Boot environment entry {entry}")
    print("PASS packaged U-Boot controller aliases, TF first, eMMC preference and rescue override")


if __name__ == "__main__":
    patch = (ROOT / "hardware/u-boot/0002-eaidk-310-boot-order.patch").read_text().splitlines()
    for setting in ("USE_PREBOOT=y", f'PREBOOT="{PREBOOT}"', "USE_BOOTCOMMAND=y", f'BOOTCOMMAND="{BOOTCMD}"'):
        require("+CONFIG_" + setting in patch, "Unexpected boot policy in the EAIDK-310 patch")
    print("PASS EAIDK-310 boot order patch")
    if len(sys.argv) > 1:
        with tempfile.TemporaryDirectory() as temp:
            check_image(Path(sys.argv[1]), Path(temp))

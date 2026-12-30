"""Extend the verified upstream series and pin the actual patches in each build."""
import hashlib
import pathlib
import re
import shutil
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATCHES = (
    ("kernel", "rk3328-fixes", "linux/101-eaidk-310-cpu-name.patch"),
    ("uboot", "eaidk-310-loader", "u-boot/0002-eaidk-310-boot-order.patch"),
)


def digest(tree, names, scope):
    # boot2deb engine's series_digest and package_inputs::Inputs::ordered.
    records = []
    for name in names:
        value = name + " " + hashlib.sha256((tree / name).read_bytes()).hexdigest()
        records.append(f"{scope} {len(value)} {value}\n")
    return hashlib.sha256("".join(records).encode()).hexdigest()


def configure(tree, locks, scope, name, source):
    patch = ROOT / "hardware" / source
    series = tree / "series" / (name + ".toml")
    text = series.read_text()
    names = tomllib.loads(text)[scope]
    if len(names) != 1:
        raise ValueError(f"Unexpected upstream series {name}")
    original = digest(tree, names, scope)
    extra = str(pathlib.PurePosixPath(names[0]).with_name(patch.name))
    shutil.copyfile(patch, tree / extra)
    updated = text.replace(f'"{names[0]}",', f'"{names[0]}",\n    "{extra}",', 1)
    if tomllib.loads(updated)[scope] != names + [extra]:
        raise ValueError("Cannot extend the board series")
    series.write_text(updated)
    final = digest(tree, names + [extra], scope)
    for lock in locks:
        body = lock.read_text()
        pin = tomllib.loads(body)[scope]
        if pin["patches"]["sha256"] != original or body.count(original) != 1:
            raise ValueError(f"Unexpected {scope} patch pin in {lock}")
        body = body.replace(original, final)
        header = f"[{scope}]\n"
        prefix, block = body.split(header, 1)
        block = re.sub(r"(?m)^revision = \d+$", f'revision = {pin["revision"] + 1}', block, count=1)
        body = prefix + header + block
        if tomllib.loads(body)[scope]["revision"] != pin["revision"] + 1:
            raise ValueError(f"{scope} package revision not updated")
        lock.write_text(body)
    print("EAIDK-310", scope, "series SHA-256", final)


if __name__ == "__main__":
    for patch_spec in PATCHES:
        configure(pathlib.Path(sys.argv[1]), [pathlib.Path(arg) for arg in sys.argv[2:]], *patch_spec)

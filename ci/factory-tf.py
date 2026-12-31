"""GitHub-only trial: add a vendor miniloader path to a *copy* of a release.

The original SD BootROM/SPL path at 32 KiB and 8 MiB stays available.
No block devices, mounts, root privileges or changes to the published image.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

MIB = 1024 * 1024
SECTOR = 512
SLOTS = {"uboot": (4*MIB, 8*MIB), "trust": (11*MIB, 15*MIB)}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args, cwd=None, data=None):
    return subprocess.run(args, check=True, text=True, input=data, cwd=cwd,
                          stdout=subprocess.PIPE).stdout.strip()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def gpt(image):
    check(image.is_file() and not image.is_symlink(), "Expected a regular scratch image")
    table = json.loads(run("sfdisk", "--json", image))["partitiontable"]
    check(table["label"] == "gpt" and table["sectorsize"] == SECTOR, "Unknown GPT")
    return table


def validate(table, prefix):
    parts = table["partitions"]
    check(len(parts) == 2 and parts[0]["name"] == "b2d-seed" and parts[1]["name"] == "rootfs"
          and parts[0]["start"] == 30720 and parts[0]["size"] == 2048 and parts[1]["start"] == 32768,
          "Expected a stock EAIDK-310 seed and root layout")
    check(len(prefix) == 16*MIB and prefix[8*MIB:8*MIB+4] == b"\xd0\x0d\xfe\xed",
          "Missing U-Boot FIT")
    for name, (start, end) in SLOTS.items():
        check(prefix[start:end] == bytes(end-start), f"Occupied {name} space, refusing to overwrite it")


def payloads(folder, prefix, rkbin):
    # Extract the existing mainline U-Boot and its control FDT, never the Linux
    # DTB. Use the load address in the release instead of a vendor default.
    fit = folder / "u-boot.itb"
    fit.write_bytes(prefix[8*MIB:11*MIB])
    images = run("fdtget", "-l", fit, "/images").splitlines()
    config = run("fdtget", fit, "/configurations", "default")
    dt = run("fdtget", fit, "/configurations/" + config, "fdt")
    check("u-boot" in images and dt in images, "Unsupported U-Boot FIT configuration")
    binary = folder / "u-boot-dtb.bin"
    with binary.open("xb") as output:
        for index, (node, kind) in enumerate((("u-boot", "standalone"), (dt, "flat_dt"))):
            entry = "/images/" + node
            check(run("fdtget", fit, entry, "type") == kind and
                  run("fdtget", fit, entry, "compression") == "none", "Unexpected FIT component")
            piece = folder / f"part{index}"
            run("dumpimage", "-T", "flat_dt", "-p", str(images.index(node)), "-o", piece, fit)
            check(piece.stat().st_size > 0, "Empty FIT component")
            if node == dt:
                check("openailab,eaidk-310" in run("fdtget", piece, "/", "compatible").split(),
                      "Wrong U-Boot board")
            output.write(piece.read_bytes())
    addr = int(run("fdtget", "-t", "x", fit, "/images/u-boot", "load"), 16)
    check(addr == int(run("fdtget", "-t", "x", fit, "/images/u-boot", "entry"), 16)
          and run("fdtget", fit, "/images/u-boot", "arch") == "arm64", "Unexpected entry point")
    print("Packaging the board's existing U-Boot at", hex(addr))
    run(rkbin / "tools/loaderimage", "--pack", "--uboot", binary.name, "uboot.img", hex(addr), cwd=folder)

    # Same BL31 as the regular release. This board's profile has no OP-TEE.
    blobs = tomllib.loads(Path("ubuntu/26.04/recipes/eaidk-310/resolute.lock").read_text())["blobs"]
    filename, digest = blobs["atf"].split("@sha256:")
    bl31 = rkbin / "bin/rk33" / filename
    check(sha(bl31) == digest, "Unexpected BL31 file")
    ini = (rkbin / "RKTRUST/RK3328TRUST.ini").read_text()
    check(f"PATH=bin/rk33/{filename}\n" in ini and "[BL32_OPTION]\nSEC=1\n" in ini
          and "[OUTPUT]\nPATH=trust.img" in ini, "Unexpected Rockchip packaging profile")
    (folder / "bin").symlink_to(rkbin / "bin", target_is_directory=True)
    (folder / "trust.ini").write_text(ini.replace("[BL32_OPTION]\nSEC=1", "[BL32_OPTION]\nSEC=0"))
    run(rkbin / "tools/trust_merger", "trust.ini", cwd=folder)
    return {name: (folder / (name + ".img")).read_bytes() for name in SLOTS}


def add_boot_partitions(image, table, prefix, blobs):
    validate(table, prefix)
    check(gpt(image) == table, "Scratch image changed")
    command = ["sgdisk"]
    for number, (name, (start, end)) in enumerate(SLOTS.items(), 3):
        check(0 < len(blobs[name]) <= end-start and any(blobs[name]), "Invalid " + name + " payload")
        command.extend([f"--new={number}:{start//SECTOR}:{end//SECTOR-1}", f"--change-name={number}:{name}"])
    run(*command, image)
    updated = gpt(image)
    entries = updated["partitions"]
    check(updated["id"] == table["id"] and len(entries) == 4 and entries[:2] == table["partitions"],
          "The original GPT entries changed")
    with image.open("r+b") as stream:
        for part, (name, (start, end)) in zip(entries[2:], SLOTS.items(), strict=True):
            check(part["name"] == name and part["start"]*SECTOR == start
                  and part["size"]*SECTOR == end-start, "Incorrect " + name + " placement")
            stream.seek(start)
            stream.write(blobs[name])
        stream.flush()
        os.fsync(stream.fileno())
        stream.seek(0)
        actual = stream.read(16*MIB)
    expected = bytearray(prefix)
    for name, (start, _) in SLOTS.items():
        expected[start:start+len(blobs[name])] = blobs[name]
    check(actual[34*SECTOR:] == expected[34*SECTOR:], "Raw boot or seed verification failed")
    check("No problems found" in run("sgdisk", "--verify", image), "GPT check failed")
    print("Verified both boot paths' placement and original GPT identities")


def check_growth(image):
    # Simulate the first-boot sfdisk command on a sparse disk with extra space.
    # p2 must still grow even with later-numbered partitions physically before p1.
    before = gpt(image)["partitions"]
    copy = image.with_name("growth-test.img")
    with image.open("rb") as src, copy.open("xb") as dest:
        dest.write(src.read(34*SECTOR))
        src.seek(-33*SECTOR, 2)
        dest.seek(src.tell())
        dest.write(src.read())
        dest.truncate(src.tell()+64*MIB)
    run("sfdisk", "--no-reread", "-f", "-N", "2", copy, data="size=+\n")
    after = gpt(copy)["partitions"]
    check(len(after) == 4 and after[1]["size"] >= before[1]["size"] + 63*MIB//SECTOR,
          "Root partition did not grow")
    for i, (old, new) in enumerate(zip(before, after, strict=True)):
        ignore = {"node", "size"} if i == 1 else {"node"}
        check({k: v for k, v in old.items() if k not in ignore} ==
              {k: v for k, v in new.items() if k not in ignore}, "Unexpected growth changes")


def main():
    check(os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch" and os.getenv("RUNNER_ARCH") == "X64"
          and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted" and os.geteuid() != 0,
          "Only run from the manual factory TF workflow")
    original = Path("original")
    source, = original.glob("*.img.*")
    check(re.fullmatch(r"eaidk-310-(ubuntu-26\.04|debian-13)-(lite|desktop)-arm64-linux-v7\.4(\.\d+)?\.img\.(xz|gz)",
                       source.name) and source.is_file() and not source.is_symlink(), "Unexpected source")
    sums = (original / "SHA256SUMS").read_text().splitlines()
    check([row.split()[0] for row in sums if len(row.split()) == 2 and
           row.split()[1] == source.name] == [sha(source)], "Release checksum mismatch")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as scratch:
        work = Path(scratch).resolve()
        image = work / "copy.img"
        with image.open("xb") as out:
            subprocess.run(["xz" if source.suffix == ".xz" else "gzip", "-dc", source], stdout=out, check=True)
        table = gpt(image)
        with image.open("rb") as stream:
            prefix = stream.read(16*MIB)
        validate(table, prefix)
        blobs = payloads(work, prefix, Path("rkbin").resolve())
        add_boot_partitions(image, table, prefix, blobs)
        check_growth(image)
        outdir = Path("experimental")
        outdir.mkdir()
        result = outdir / (source.name.split(".img.")[0] + "-factory-tf.img.xz")
        with result.open("xb") as out:
            subprocess.run(["xz", "-T2", "-3", "-c", image], stdout=out, check=True)
        subprocess.run(["xz", "-t", result], check=True)
        (outdir / "SHA256SUMS").write_text(f"{sha(result)}  {result.name}\n")
        shutil.copyfile("rkbin/LICENSE", outdir / "rkbin-LICENSE.txt")
        print("Experimental artifact only. Cold boot with factory eMMC still needs a hardware test.")


if __name__ == "__main__":
    main()

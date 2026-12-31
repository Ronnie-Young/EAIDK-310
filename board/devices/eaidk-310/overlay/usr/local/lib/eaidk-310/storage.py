"""EAIDK-310 storage manager. Disk changes always require a local confirmation."""
import argparse
import contextlib
import fcntl
import gzip
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import threading
import uuid
from dataclasses import dataclass

MIB = 1024 ** 2
SECTOR = 512
START = time.monotonic()
STATE = Path("/var/lib/eaidk-310/retire-tf.json")
SCRIPT = "usr/local/lib/eaidk-310/storage.py"
IMAGE_RECORD = "etc/eaidk-release"
SYS = Path("/sys/class/block")
LOADER_START = 32 * 1024
SEED = 15 * MIB
DATA = 16 * MIB
LINUX = "0fc63daf-8483-4772-8e79-3d69d8477de4"
BASIC = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"
SWAP = "0657fd6d-a4ab-43c4-84e5-0933c84b4f4f"


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def run(*args, data=None):
    return subprocess.run([str(arg) for arg in args], text=True, input=data,
                          check=True, stdout=subprocess.PIPE).stdout.strip()


def ask(label, default=""):
    pause_progress()
    reply = input(f"  {label} [{default or 'Q to cancel'}] > ").strip()
    if reply.lower() in {"q", "quit"} or (not reply and not default):
        raise KeyboardInterrupt
    return reply or default


def confirm(phrase):
    pause_progress()
    print(f"\n  Enter exactly {phrase} to proceed. Anything else cancels.")
    if input("  > ").strip() != phrase:
        raise KeyboardInterrupt


def human(n):
    for scale, unit in ((1024*MIB, "GiB"), (MIB, "MiB"), (1024, "KiB")):
        if n >= scale:
            return f"{n / scale:.2f} {unit}"
    return f"{n} B"


def clock(seconds):
    h, rem = divmod(int(seconds), 3600)
    return f"{h:02d}:{rem // 60:02d}:{rem % 60:02d}"


ACTION = ""
CHANGED = START
ACTIVE_METER = None
IO_LOCK = threading.Lock()


def pause_progress():
    global ACTION, ACTIVE_METER
    with IO_LOCK:
        ACTIVE_METER = None
        if ACTION and time.monotonic() - CHANGED >= 1 and sys.stdout.isatty():
            print()
        ACTION = ""


def stage(name):
    global ACTION, CHANGED, ACTIVE_METER
    with IO_LOCK:
        ACTIVE_METER = None
        ACTION, CHANGED = name, time.monotonic()
        print(f"\n  [{clock(CHANGED-START)}] {name}", flush=True)


def heartbeat(stop):
    # Long scans, mkfs and sync have no reliable byte counters.
    tty = sys.stdout.isatty() and os.getenv("TERM", "dumb") != "dumb"
    while not stop.wait(1 if tty else 10):
        with IO_LOCK:
            if ACTIVE_METER is not None:
                ACTIVE_METER.render(ACTIVE_METER.done, False)
            elif ACTION:
                now = time.monotonic()
                line = f"  {clock(now-START)}  {ACTION}  ({clock(now-CHANGED)})"
                if tty:
                    print("\r" + line[:shutil.get_terminal_size().columns-1].ljust(
                        shutil.get_terminal_size().columns-1), end="", flush=True)
                else:
                    print(line, flush=True)


class Meter:
    """Byte-based progress for one stage. Keep unknown totals explicit."""

    def __init__(self, title, total=None):
        global ACTIVE_METER
        pause_progress()
        self.title, self.total = title, total
        self.started = time.monotonic()
        self.last = 0
        self.lines = 0
        self.done = 0
        with IO_LOCK:
            ACTIVE_METER = self

    def update(self, done, final=False):
        global ACTIVE_METER
        with IO_LOCK:
            self.done = done
            self.render(done, final)
            if final:
                ACTIVE_METER = None

    def render(self, done, final):
        now = time.monotonic()
        if not final and now - self.last < 0.35:
            return
        self.last = now
        rate = done / max(0.001, now - self.started)
        width = shutil.get_terminal_size().columns
        if final:
            self.total = done
        pct = min(99, int(100 * done / self.total)) if self.total else 0
        if final:
            pct = 100
        ticks = pct // 5
        bar = "#" * ticks + "." * (20 - ticks)
        eta = clock(max(0, self.total - done) / rate) if self.total and rate else "--:--:--"
        parts = [f"{self.title} [{bar}] {pct:3d}%" if self.total else self.title,
                 f"{human(done)} / {human(self.total) if self.total else '?'}   {human(rate)}/s",
                 f"ETA {eta}   Total {clock(now-START)}"]
        ansi = (sys.stdout.isatty() and os.getenv("TERM", "dumb") != "dumb"
                and "NO_COLOR" not in os.environ and width >= 42)
        if ansi and self.lines:
            print(f"\033[{self.lines}A", end="")
        line = "  ".join(parts)
        lines = [line] if width > len(line) else parts
        for line in lines:
            print(("\033[2K" if ansi else "") + line, flush=True)
        self.lines = len(lines)


def optional(path):
    try:
        return path.read_text().strip()
    except FileNotFoundError:
        return ""


def clean(value):
    return re.sub(r"[^a-zA-Z0-9 ._:+/=-]", "?", str(value or ""))[:100]


@dataclass
class Disk:
    path: str
    kind: str
    model: str
    size: int
    ident: str
    sequence: str
    sector: int
    ro: bool
    parts: list
    busy: bool

    def describe(self):
        return f"{self.path}  {self.kind}  {clean(self.model)}  {human(self.size)}"

    def part(self, index):
        return self.path + ("p" if self.path[-1].isdigit() else "") + str(index)

    def fingerprint(self):
        return (self.path, self.kind, self.size, self.ident, self.sequence, self.sector)


def disks():
    cols = "NAME,TYPE,SIZE,LOG-SEC,MODEL,SERIAL,TRAN,RO,MAJ:MIN,MOUNTPOINTS,PARTUUID,PARTLABEL,FSTYPE"
    rows = json.loads(run("lsblk", "-Jb", "-o", cols))["blockdevices"]
    mounts = {line.split()[2] for line in Path("/proc/1/mountinfo").read_text().splitlines()}
    swaps = {os.path.realpath(line.split()[0]) for line in Path("/proc/swaps").read_text().splitlines()[1:]}
    result = []
    for row in rows:
        name = row["name"]
        if row["type"] != "disk":
            continue
        node = SYS / name
        if re.fullmatch(r"mmcblk\d+", name):
            kind = {"MMC": "eMMC", "SD": "TF"}.get(optional(node / "device/type"))
            if not kind or (kind == "eMMC" and not (SYS / (name+"boot0")).exists()):
                continue
            ident = optional(node / "device/cid")
        elif re.fullmatch(r"sd[a-z]+", name) and row["tran"] == "usb":
            kind = "USB"
            ident = row.get("serial") or ""
        else:
            continue
        parts = row.get("children", [])
        busy = False
        for part in [row] + parts:
            if (part["maj:min"] in mounts or any(part.get("mountpoints") or [])
                    or ("/dev/" + part["name"]) in swaps
                    or any((SYS / part["name"] / "holders").iterdir())
                    or (part is not row and part["type"] != "part")):
                busy = True
        result.append(Disk("/dev/" + name, kind, row.get("model") or optional(node / "device/name"),
                           int(row["size"]), ident, optional(node / "diskseq"),
                           int(row["log-sec"]), bool(row["ro"]), parts, busy))
    return result


def root_disk(inventory):
    major = run("findmnt", "-nro", "MAJ:MIN", "/")
    matches = [(d, p) for d in inventory for p in d.parts if p["maj:min"] == major and p["type"] == "part"]
    require(len(matches) == 1, "Root must be a direct partition of one known disk.")
    disk, part = matches[0]
    require(part.get("fstype") == "ext4" and part.get("partuuid"), "Unknown root filesystem.")
    return disk, part["partuuid"].lower()


def safe_target(src, disk):
    require(src.path != disk.path, "Refusing the running system disk.")
    require(disk.kind in ("TF", "eMMC", "USB") and disk.sequence.isdigit(),
            "Unknown target or disk identity.")
    require(not disk.busy and not disk.ro and disk.sector == SECTOR,
            "Target is mounted, in use, read-only or not a 512-byte-sector disk.")
    require(disk.kind == "USB" or bool(re.fullmatch("[0-9a-fA-F]{32}", disk.ident)),
            "Cannot verify card identity.")


def recheck(src, dst, layout=True):
    items = disks()
    original, _ = root_disk(items)
    require(original.fingerprint() == src.fingerprint(), "Source changed.")
    same = [item for item in items if item.fingerprint() == dst.fingerprint()]
    require(len(same) == 1, "Target changed or was removed.")
    current = same[0]
    safe_target(original, current)
    if layout:
        require(current.parts == dst.parts, "Partition information changed. Review the plan again.")
    require(Path(dst.path).is_block_device() and not Path(dst.path).is_symlink(), "Invalid target node.")
    return current


def parse_size(value):
    match = re.fullmatch(r"([1-9][0-9]{0,6})(M|MiB|G|GiB)?", value, re.I)
    require(match, "Use whole MiB, for example 256M or 1G.")
    return int(match[1]) * (1024 if (match[2] or "").lower().startswith("g") else 1)


@dataclass
class Part:
    role: str
    start: int
    size: int
    boot: bool = False
    uid: str = ""

    def __post_init__(self):
        self.uid = str(uuid.uuid4())

    def spec(self):
        kind = {"b2d-seed": BASIC, "swap": SWAP}.get(self.role, LINUX)
        # GPT bit 63 prevents systemd auto-activating a swap partition before
        # set-memory applies the user's chosen policy and priorities.
        attr = ', attrs="LegacyBIOSBootable"' if self.boot else ""
        if self.role == "swap":
            attr = ', attrs="63"'
        return (f'start={self.start // SECTOR}, size={self.size // SECTOR}, '
                f'type={kind}, uuid={self.uid}, name="{self.role}"{attr}')


def layout(size, boot=0, tmp=0, swap=0):
    require(size % SECTOR == 0, "Unaligned disk size.")
    parts = [Part("b2d-seed", SEED, MIB)]
    offset = DATA
    for role, amount, minimum in (("boot", boot, 128), ("tmp", tmp, 32), ("swap", swap, 16)):
        if amount:
            require(amount >= minimum and (role != "swap" or amount <= 4096),
                    f"Invalid {role} size. Minimum {minimum} MiB, maximum swap 4096 MiB.")
            parts.append(Part(role, offset, amount*MIB, role == "boot"))
            offset += amount*MIB
    remaining = (size - 33*SECTOR - offset) // 4096 * 4096
    require(remaining > 0, "No space left for root.")
    parts.append(Part("rootfs", offset, remaining, not boot))
    return parts


def partition(disk, parts):
    stage("Writing GPT and waiting for partition devices")
    spec = "label: gpt\nunit: sectors\n\n" + "\n".join(p.spec() for p in parts) + "\n"
    run("sfdisk", "--lock=yes", "--wipe", "always", "--wipe-partitions", "always", disk.path, data=spec)
    stage("Waiting for devices and checking partition sizes and identifiers")
    run("udevadm", "settle", "--timeout=20")
    nodes = {}
    for i, p in enumerate(parts, 1):
        path = disk.part(i)
        sysdir = SYS / Path(path).name
        require(Path(path).is_block_device() and sysdir.resolve().parent == (SYS / Path(disk.path).name).resolve()
                and int((sysdir / "size").read_text()) * SECTOR == p.size
                and int((sysdir / "start").read_text()) * SECTOR == p.start
                and run("lsblk", "-ndro", "PARTUUID", path).lower() == p.uid,
                f"Unexpected partition geometry on {path}")
        nodes[p.role] = path
    return nodes


@contextlib.contextmanager
def mounted(node, folder, options, fs="ext4"):
    folder.mkdir(exist_ok=True)
    require(not folder.is_symlink(), "Refusing symlink mount point.")
    run("mount", "-t", fs, "-o", "nodev,nosuid,noexec," + options, node, folder)
    try:
        yield folder
    finally:
        run("umount", folder)


def device_seed(disk):
    seed = disk.part(1)
    rows = [p for p in disk.parts if p["name"] == Path(seed).name and
            p["partlabel"] == "b2d-seed" and p["fstype"] == "vfat" and int(p["size"]) == MIB]
    require(len(rows) == 1, "No matching project seed on " + disk.path)
    require(not any(rows[0].get("mountpoints") or []), "Unmount the project seed first: " + seed)
    require(int((SYS / Path(seed).name / "start").read_text()) * SECTOR == SEED, "Unexpected seed position.")
    return seed


def boot_order(choice):
    return "emmc (eMMC first, then TF)" if choice == "emmc" else "auto (TF first, then eMMC)"


def has_marker(path):
    # An I/O error must not be reported as a successful switch to TF first.
    try:
        path.stat()
    except FileNotFoundError:
        return False
    return True


def read_preference(node, work):
    with mounted(node, work / "seed", "ro", "vfat") as folder:
        return "emmc" if has_marker(folder / "EMMC.PRI") else "auto"


def show_boot_order(work, items, current):
    print("  Saved policy ", boot_order(current))
    cards = [d for d in items if d.kind == "TF"]
    if not cards:
        print("  No TF detected. With no card, U-Boot tries eMMC.")
    elif current == "emmc":
        # Only a TF override can change eMMC-first. Never mount a non-project
        # partition or depend on the removable card to save the eMMC policy.
        try:
            require(len(cards) == 1, "Ambiguous TF device.")
            node = device_seed(cards[0])
            with mounted(node, work / "tf-seed", "ro", "vfat") as folder:
                rescue = has_marker(folder / "RESCUE.TF")
        except (ValueError, OSError, subprocess.CalledProcessError):
            print("  TF override unknown. RESCUE.TF on the card's first partition forces TF first.")
        else:
            print("  With this card, TF first (RESCUE.TF overrides eMMC)." if rescue else
                  "  With this card, eMMC first. Use sudo set-boot auto to try TF first.")
    else:
        print("  With a bootable TF inserted, U-Boot tries TF first. No button needed.")


def preference(seed, choice):
    flag = seed / "EMMC.PRI"
    if choice == "emmc":
        flag.write_text("mmc0 mmc1\n")
    else:
        flag.unlink(missing_ok=True)
    os.sync()
    require(has_marker(flag) == (choice == "emmc"), "Could not persist boot preference.")


def boot_menu(work, choice):
    stage("Identifying the running disk and the eMMC boot policy")
    items = disks()
    src, _ = root_disk(items)
    print("  Running from", src.describe())
    cards = [d for d in items if d.kind == "eMMC"]
    require(len(cards) == 1, "Cannot identify the onboard eMMC.")
    disk = cards[0]
    print("  Onboard     ", disk.describe())
    labels = {p["name"]: p.get("partlabel") for p in disk.parts}
    factory = ("uboot", "trust", "boot_linux", "rootfs")
    if labels == {Path(disk.part(i)).name: name for i, name in enumerate(factory, 1)}:
        print("  Factory-style eMMC layout. No project boot preference is stored here.")
        if src.kind == "TF":
            print("  The current root is already on TF. The factory loader may still start Fedora next time.")
            print("  Preview migration with sudo install-system --plan.")
            print("  Choose eMMC and auto (TF first). Actual installation erases the entire eMMC.")
        print("  To boot TF manually, hold MASKROM, press and release RESET, then release MASKROM.")
        if choice in (None, "status"):
            return
        raise ValueError("Factory firmware cannot save this preference. No disk was changed.")
    seed = device_seed(disk)
    current = read_preference(seed, work)
    if choice == "status":
        show_boot_order(work, items, current)
        return
    if not choice:
        choice = ask("Priority (auto or tf = TF first / emmc = eMMC first)", current).lower()
    require(choice in {"auto", "tf", "emmc"}, "Unknown boot order.")
    print("  Change from", boot_order(current), "to", boot_order(choice))
    confirm("SET " + choice)
    stage("Saving and verifying the eMMC boot preference")
    with mounted(seed, work / "seed", "rw", "vfat") as folder:
        preference(folder, choice)
    saved = read_preference(seed, work)
    require(saved == ("emmc" if choice == "emmc" else "auto"), "Boot preference read-back failed.")
    print("  Saved for the next boot. No system partition was changed.")
    show_boot_order(work, disks(), saved)


def image_checksum(path):
    match = re.fullmatch(
        r"eaidk-310-(?:build-([1-9][0-9]*)\.([1-9][0-9]*)-)?"
        r"(?:debian-13|ubuntu-26\.04)-(?:lite|desktop)-arm64-linux-v[0-9.]+\.img\.(?:xz|gz)",
        path.name)
    require(match and path.is_file(), "Select one original project .img.xz or .img.gz file.")
    # A later publishing attempt may include an unchanged image from this run.
    run_number, attempt = match.groups()
    if run_number:
        manifests = []
        for manifest in path.parent.glob(f"SHA256SUMS-build-{run_number}.*.txt"):
            published = re.fullmatch(rf"SHA256SUMS-build-{run_number}\.([1-9][0-9]*)\.txt", manifest.name)
            if published and int(published[1]) >= int(attempt):
                manifests.append(manifest)
    else:
        manifests = [path.parent / "SHA256SUMS"]
    digests = set()
    for manifest in manifests:
        require(manifest.is_file() and not manifest.is_symlink() and manifest.stat().st_size <= 65536,
                "Invalid checksum file: " + manifest.name)
        rows = [line.split() for line in manifest.read_text().splitlines()]
        matches = [row[0] for row in rows if len(row) == 2 and row[1] in (path.name, "./" + path.name)]
        if matches:
            require(len(matches) == 1 and re.fullmatch(r"[0-9a-f]{64}", matches[0]),
                    "Invalid checksum record in " + manifest.name)
            digests.add(matches[0])
    require(len(digests) == 1, "Expected one matching SHA-256. Put the Release checksum file beside the image.")
    return digests.pop()


def image_source(path, scratch, work, stack):
    """Trust only the chosen Release bundle. Never execute the image's code."""
    stage("Opening the selected Release and matching its checksum record")
    path = path.resolve(strict=True)
    expected = image_checksum(path)
    stage("Checking the Release SHA-256")
    meter = Meter("Read", path.stat().st_size)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(MIB):
            digest.update(chunk)
            meter.update(stream.tell())
        meter.update(stream.tell(), True)
    require(digest.hexdigest() == expected, "Image checksum mismatch.")
    scratch = (scratch or path.parent).resolve(strict=True)
    require(run("findmnt", "-nro", "FSTYPE", "-T", scratch) not in ("tmpfs", "ramfs"),
            "Use a disk-backed scratch directory, not RAM.")
    name = stack.enter_context(tempfile.TemporaryDirectory(prefix=".eaidk-", dir=scratch))
    raw = Path(name) / "disk.img"
    stage("Unpacking the original image to " + str(scratch))
    step = Meter("Unpack input", path.stat().st_size)
    limit = shutil.disk_usage(scratch).free - 256*MIB
    verified = hashlib.sha256()
    with path.open("rb") as source, raw.open("xb") as output:
        require(source.seekable(), "Unsupported image source.")
        # Recheck the bytes passed to the decoder in case the file was
        # replaced or edited after verification.
        class Input:
            def read(self, count=-1):
                chunk = source.read(count)
                verified.update(chunk)
                return chunk

        reader = lzma.open if path.suffix == ".xz" else gzip.open
        with reader(Input(), "rb") as stream:
            while chunk := stream.read(MIB):
                require(output.tell() + len(chunk) <= limit, "Insufficient scratch space. Use --scratch on a larger disk.")
                output.write(chunk)
                step.update(source.tell())
            step.update(source.tell(), True)
    require(verified.hexdigest() == expected, "Image changed during decompression.")
    stage("Checking the image GPT and mounting the source read-only")
    table = json.loads(run("sfdisk", "--json", raw))["partitiontable"]
    parts = table["partitions"]
    require(table["label"] == "gpt" and table["sectorsize"] == SECTOR and len(parts) == 2
            and parts[0]["start"]*SECTOR == SEED and parts[1]["start"]*SECTOR == DATA
            and parts[1]["name"] == "rootfs", "Unknown image layout.")
    opts = f"ro,noload,loop,offset={DATA},sizelimit={parts[1]['size']*SECTOR}"
    root = stack.enter_context(mounted(raw, work / "image", opts))
    return root, raw


def boot_bytes(source):
    with Path(source).open("rb", buffering=0) as stream:
        stream.seek(LOADER_START)
        blob = stream.read(SEED - LOADER_START)
    itb = 8*MIB-LOADER_START
    require(len(blob) == SEED-LOADER_START and len(set(blob[:512])) > 2
            and blob[itb:itb+4] == b"\xd0\x0d\xfe\xed", "Invalid Rockchip boot area.")
    return blob


def write_extent(disk, start, blob):
    # Write only reserved raw sectors, never an eMMC hardware boot partition.
    require(LOADER_START <= start < start+len(blob) <= SEED, "Invalid loader offset.")
    with os.fdopen(os.open(disk.path, os.O_RDWR | os.O_EXCL | os.O_NOFOLLOW), "r+b", buffering=0) as dev:
        require(optional(SYS / Path(disk.path).name / "diskseq") == disk.sequence,
                "Target changed before writing boot sectors.")
        dev.seek(start)
        meter = Meter("Raw write", len(blob))
        for index in range(0, len(blob), MIB):
            chunk = blob[index:index+MIB]
            require(dev.write(chunk) == len(chunk), "Short write to boot region.")
            meter.update(index + len(chunk))
        os.fsync(dev.fileno())
        meter.update(len(blob), True)
        dev.seek(start)
        check = Meter("Raw read-back", len(blob))
        for index in range(0, len(blob), MIB):
            chunk = blob[index:index+MIB]
            require(dev.read(len(chunk)) == chunk, "Boot region verification failed.")
            check.update(index + len(chunk))
        check.update(len(blob), True)


def install_boot(disk, blob):
    stage("Writing and reading back U-Boot")
    split = 8*MIB - LOADER_START
    write_extent(disk, 8*MIB, blob[split:])
    stage("Writing and reading back the first-stage loader")
    write_extent(disk, LOADER_START, blob[:split])


EXCLUDE = ("dev", "proc", "sys", "run", "tmp", "boot", "lost+found", "var/lib/eaidk-memory/swapfile",
           "etc/eaidk-swap.partuuid", "var/lib/eaidk-310/retire-tf.json", "var/lib/boot2deb/install")
COPY = ("rsync", "-aHAXSx", "--numeric-ids", "--no-inc-recursive", "--no-human-readable")


def copy_args(root, boot):
    if boot:
        return [*COPY, str(root / "boot") + "/"]
    return [*COPY, *["--exclude=/" + path for path in EXCLUDE], str(root).rstrip("/") + "/"]


def usage(args, empty):
    stats = run(*args[:-1], "--dry-run", "--stats", args[-1], str(empty) + "/")
    def number(key):
        match = re.search("^" + key + r": ([\d,]+)", stats, re.M)
        require(match, "Unable to measure system files.")
        return int(match[1].replace(",", ""))
    return number("Total file size"), number("Number of files")


def copy_tree(args, dest, label, total):
    stage("Copying " + label)
    meter = Meter(label, total)
    cmd = [*args[:-1], "--info=progress2,name0", "--outbuf=L", args[-1], str(dest) + "/"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, errors="replace") as proc:
        for line in proc.stdout:
            match = re.match(r"\s*([0-9,]+)\s+\d+%", line)
            if match:
                meter.update(int(match[1].replace(",", "")))
        require(proc.wait() == 0, "File transfer failed. Keep the source medium.")
    meter.update(total, True)


def menu_text(text, root_id, separate):
    """Fix all kernel entries for the new GPT, preserving other kernel options."""
    result, count = [], 0
    for line in text.splitlines():
        if line.lstrip().startswith("append "):
            line, n = re.subn(r"(?<!\S)root=\S+", f"root=PARTUUID={root_id}", line)
            require(n == 1 and "rootwait" in line.split(), "Unexpected kernel command line.")
            count += 1
        elif match := re.fullmatch(r"(\s*(?:linux|kernel|initrd|fdt)\s+)/(?:boot/)?([^\s/]+)\s*", line):
            require(match[2] not in (".", ".."), "Invalid boot path.")
            line = match[1] + ("/" if separate else "/boot/") + match[2]
        result.append(line)
    require(count and count == len(re.findall(r"^\s*label\s+", text, re.M)), "Missing kernel entries.")
    return "\n".join(result) + "\n"


def validate_boot(root, text):
    paths = re.findall(r"^\s*(linux|kernel|initrd|fdt)\s+/(?:boot/)?([^\s/]+)\s*$", text, re.M)
    fields = {key for key, _ in paths}
    require(fields >= {"initrd", "fdt"} and fields & {"linux", "kernel"}, "Incomplete boot menu.")
    for _, name in paths:
        path = root / "boot" / name
        require(path.is_file() and path.stat().st_size and path.resolve().is_relative_to((root / "boot").resolve()),
                f"Missing or invalid /boot/{name}")


def fstab_text(original, parts, ramtmp):
    lines = []
    for line in original.splitlines():
        fields = line.split()
        if not fields or fields[0].startswith("#"):
            lines.append(line)
        elif len(fields) >= 3 and fields[1] in ("/", "/tmp", "/boot"):
            continue
        else:
            raise ValueError("Unmanaged fstab entry. Migrate additional mounts separately before copying.")
    by_role = {p.role: p for p in parts}
    for role, path, opts, check in (("rootfs", "/", "errors=remount-ro", 1),
                                    ("boot", "/boot", "defaults", 2),
                                    ("tmp", "/tmp", "nodev,nosuid", 2)):
        if role in by_role:
            lines.append(f"PARTUUID={by_role[role].uid} {path} ext4 {opts} 0 {check}")
    if ramtmp:
        lines.append(f"tmpfs /tmp tmpfs mode=1777,nodev,nosuid,size={ramtmp}M 0 0")
    return "\n".join(lines) + "\n"


def recommended_boot_mib(size):
    """Room for the current boot files, a second set and ext4 metadata."""
    amount, files = size
    space = 2 * (amount + files * 4096) + 32 * MIB
    return max(128, ((space + 16*MIB - 1) // (16*MIB)) * 16)


def partition_config(custom, boot_size):
    boot = tmp = swap = ramtmp = 0
    if custom:
        estimate = recommended_boot_mib(boot_size)
        print(f"  Current /boot files: {human(boot_size[0])}. Keep them on root for shared free space.")
        boot_spec = ask(f"/boot root, auto (separate {estimate} MiB) or ext4 size, e.g. 256M", "root")
        if boot_spec == "auto":
            boot = estimate
        elif boot_spec != "root":
            boot = parse_size(boot_spec)
        temp = ask("/tmp default, tmpfs limit (ram:128M) or separate ext4 size (256M)", "default")
        if temp.startswith("ram:"):
            ramtmp = parse_size(temp[4:])
            require(16 <= ramtmp <= 512, "Choose a tmpfs limit of 16 to 512 MiB.")
        elif temp != "default":
            tmp = parse_size(temp)
        disk = ask("Swap via set-memory or dedicated partition, e.g. 512M", "managed")
        if disk != "managed":
            swap = parse_size(disk)
    return boot, tmp, swap, ramtmp


def sufficient(parts, sizes):
    by_role = {p.role: p.size for p in parts}
    for key in ("rootfs", "boot"):
        if key not in by_role:
            continue
        amount, files = sizes[key]
        if key == "rootfs" and "boot" not in by_role:
            amount += sizes["boot"][0]
            files += sizes["boot"][1]
        # Allow space for ext4 metadata, small-file rounding and first-boot writes.
        minimum = amount + files*4096 + max(32*MIB, amount//12)
        require(by_role[key] >= minimum,
                f"{key} needs approximately {human(minimum)} with metadata and headroom. No write started.")


def show_plan(src, target, root, parts, sizes, ramtmp, retire, priority):
    print("\n  EAIDK-310  /  WRITE PLAN\n  " + "-" * 65)
    print("  Running     ", src.describe())
    print("  Install     ", "Current system, accounts and files" if root == Path("/") else "Clean Release")
    record = root / IMAGE_RECORD
    if record.is_file() and not record.is_symlink() and record.stat().st_size <= 4096:
        version = re.search(rb"^IMAGE_VERSION=([1-9][0-9]*\.[1-9][0-9]*)$", record.read_bytes(), re.M)
        if version:
            print("  Source image #" + version[1].decode("ascii"))
    print("  ERASE       ", target.describe(), f"({target.size} bytes)")
    for old in target.parts:
        print(f"    REMOVE    /dev/{old['name']}  {human(old['size'])}  {clean(old['fstype'])}  {clean(old['partlabel'])}")
    print(f"  Copy        {human(sum(s[0] for s in sizes.values()))} of files plus loader")
    print("  New GPT     Rockchip loader at 32 KiB and 8 MiB")
    for i, p in enumerate(parts, 1):
        kind = {"b2d-seed": "FAT", "swap": "swap", "data": "ext4"}.get(p.role, "ext4")
        print(f"    {target.part(i):18s} {p.role:10s} {kind:6s} {human(p.size):>12s} {'bootable' if p.boot else ''}")
    roles = {p.role for p in parts}
    print("  /boot       ", "separate ext4" if "boot" in roles else "inside root",
          f"({human(sizes['boot'][0])} of boot files)")
    if any(p.role == "boot" and p.size < recommended_boot_mib(sizes["boot"])*MIB for p in parts):
        print("  Warning: limited /boot headroom for a second kernel and initramfs.")
    print("  /tmp        ", f"tmpfs cap {ramtmp} MiB" if ramtmp else "separate ext4" if "tmp" in roles else "system default")
    print("  Swap        ", "ZRAM + dedicated swap" if "swap" in roles else "managed by set-memory")
    print("  Boot order  ", boot_order(priority) if target.kind == "eMMC" else "existing eMMC policy unchanged")
    print("  Source      ", "keep, offer TF formatting AFTER a successful eMMC boot" if retire else "keep unchanged")
    if target.kind == "USB":
        print("  USB is a portable copy. This U-Boot cannot boot it directly.")
    print("  All existing partitions and data on the TARGET will be lost.")


def write_config(dest, parts, menu, fstab, retire):
    stage("Updating root PARTUUID, fstab and all extlinux kernel entries")
    for relative in ("etc", "boot", "boot/extlinux", "var", "var/lib", "var/lib/eaidk-310"):
        path = dest / relative
        require(not path.is_symlink(), f"Refusing redirected {relative}")
    for relative, text in (("etc/fstab", fstab), ("boot/extlinux/extlinux.conf", menu)):
        path = dest / relative
        require(path.is_file() and not path.is_symlink(), "Unexpected target configuration.")
        path.write_text(text)
    state = dest / "var/lib/eaidk-310"
    state.mkdir(exist_ok=True, mode=0o700)
    if retire:
        ticket = state / "retire-tf.json"
        with ticket.open("x") as out:
            json.dump(retire, out)
        ticket.chmod(0o600)
    stage("Configuring temporary storage and swap on the new disk")
    conf = dest / "etc/eaidk-memory.conf"
    require(not conf.is_symlink(), "Unsafe memory configuration.")
    part = next((p for p in parts if p.role == "swap"), None)
    if part:
        (dest / "etc/eaidk-swap.partuuid").write_text(part.uid + "\n")
        (dest / "etc/eaidk-swap.partuuid").chmod(0o644)
        (dest / "etc/eaidk-memory.disabled").unlink(missing_ok=True)
        conf.write_text(f"mode=hybrid\nswap={part.size//MIB}MiB\n")
    elif "mode=writeback" in optional(conf).splitlines():
        # Never carry approval for a raw partition over to another device.
        conf.write_text("mode=zram\n")
    if conf.exists():
        conf.chmod(0o644)


def mkext(node, label, files):
    stage(f"Formatting {node} as ext4 ({label})")
    inodes = max(8192, files * 2, int(run("blockdev", "--getsize64", node)) // 16384)
    run("mkfs.ext4", "-q", "-m", "1", "-b", "4096", "-L", label,
        "-O", "^orphan_file,^metadata_csum_seed", "-N", str(inodes), node)


def format_partitions(nodes, sizes, work, priority):
    stage("Creating the FAT seed partition and boot preference")
    run("mkfs.fat", "-F", "12", "-n", "B2D-SEED", nodes["b2d-seed"])
    with mounted(nodes["b2d-seed"], work / "seed", "rw", "vfat") as folder:
        (folder / "seed.txt").write_text("# EAIDK-310\n")
        preference(folder, priority)
    if "boot" in nodes:
        mkext(nodes["boot"], "boot", sizes["boot"][1])
    if "tmp" in nodes:
        mkext(nodes["tmp"], "tmp", 0)
        stage("Setting permissions on the temporary filesystem")
        with mounted(nodes["tmp"], work / "tmp", "rw") as folder:
            folder.chmod(0o1777)
    if "swap" in nodes:
        stage("Initializing dedicated Linux swap")
        run("mkswap", "-L", "eaidk-swap", nodes["swap"])
    mkext(nodes["rootfs"], "rootfs", sum(value[1] for value in sizes.values()))


def verify_critical(source, dest, menu, fstab):
    stage("Checking target boot files, partition references and installed tools")
    require((dest / "etc/fstab").read_text() == fstab and
            (dest / "boot/extlinux/extlinux.conf").read_text() == menu, "Target configuration changed.")
    validate_boot(dest, menu)
    paths = [SCRIPT, "usr/local/bin/install-system", "usr/local/bin/set-boot",
             "usr/local/bin/set-memory", "usr/lib/boot2deb/first-boot"]
    if (source / IMAGE_RECORD).is_file() and not (source / IMAGE_RECORD).is_symlink():
        require((dest / IMAGE_RECORD).is_file() and not (dest / IMAGE_RECORD).is_symlink(),
                "Missing image version on target.")
        paths.append(IMAGE_RECORD)
    paths += ["boot/" + name for name in re.findall(
        r"^\s*(?:linux|kernel|initrd|fdt)\s+/(?:boot/)?([^\s/]+)\s*$", menu, re.M)]
    total = sum((source / name).stat().st_size for name in paths)
    done = 0
    progress = Meter("Verify", total)
    for relative in paths:
        with (source / relative).open("rb") as src, (dest / relative).open("rb") as dst:
            while block := src.read(MIB):
                require(dst.read(len(block)) == block, "Read-back mismatch for " + relative)
                done += len(block)
                progress.update(done)
            require(not dst.read(1), "Extra bytes in " + relative)
    progress.update(done, True)


def select_target(inventory, src):
    available = []
    for disk in inventory:
        try:
            safe_target(src, disk)
        except ValueError as exc:
            print(f"  --  {disk.describe()}  ({exc})")
        else:
            available.append(disk)
            print(f"  [{len(available)}] {disk.describe()}")
    require(available, "No eligible target. Check for auto-mounted partitions or active swap.")
    n = ask("Target number")
    require(n.isdigit() and 1 <= int(n) <= len(available), "No such target.")
    return available[int(n)-1]


def install(args, work, stack):
    stage("Identifying the running system and available media")
    src, source_id = root_disk(disks())
    print("  Running from", src.describe())
    choice = ask("1 Migrate current system   2 Clean Release   Q Cancel", "1")
    require(choice in ("1", "2"), "Invalid source choice.")
    if choice == "1":
        root, raw = Path("/"), src.path
        stage("Checking first boot, live mounts and source loader")
        require(Path("/var/lib/boot2deb/first-boot.done").exists(), "Wait for first boot and auto-growth.")
        require(src.sector == SECTOR, "Unsupported source sector size.")
        device_seed(src)
        print("  Includes local users, software, keys and files. Stop databases and applications first.")
        print("  Other mounted filesystems, transient data and the managed swap file are excluded.")
        for mount in run("findmnt", "-rn", "-o", "TARGET,SOURCE").splitlines():
            path, _, dev = mount.partition(" ")
            if path not in ("/", "/boot", "/tmp") and dev.startswith("/dev/"):
                require(path.startswith(("/dev/", "/mnt/", "/media/", "/run/")) or path in ("/mnt", "/media", "/dev"),
                        "Additional mount needs separate backup: " + path)
    else:
        selected = Path(ask("Path to .img.xz or .img.gz beside its Release checksum file")).expanduser()
        root, raw = image_source(selected, args.scratch, work, stack)
        print("  New installation from", clean(selected.name))
    stage("Validating the EAIDK-310 system, boot area and source configuration")
    require((root / SCRIPT).is_file() and (root / "boot/mk_extlinux").is_file(),
            "Use a current EAIDK-310 image that includes the storage tools.")
    require(not (root / "boot").is_symlink() and not (root / "etc").is_symlink(), "Unsupported source paths.")
    loader = boot_bytes(raw)
    original = (root / "etc/fstab").read_text()
    menu = (root / "boot/extlinux/extlinux.conf").read_text()
    validate_boot(root, menu)
    stage("Listing target candidates and checking mounts, swaps and device holders")
    dst = select_target(disks(), src)
    empty = work / "empty"
    empty.mkdir()
    jobs = {"rootfs": copy_args(root, False), "boot": copy_args(root, True)}
    stage("Counting boot files for the layout preview")
    sizes = {"boot": usage(jobs["boot"], empty)}
    custom = ask("Layout  1 Automatic   2 Custom partitions", "1")
    require(custom in ("1", "2"), "Invalid layout.")
    boot, tmp, swap, ramtmp = partition_config(custom == "2", sizes["boot"])
    stage("Planning the partitions, mount points and boot entries")
    parts = layout(dst.size, boot, tmp, swap)
    new_menu = menu_text(menu, parts[-1].uid, bool(boot))
    fstab = fstab_text(original, parts, ramtmp)
    priority = "auto"
    if dst.kind == "eMMC":
        priority = ask("Boot after install (auto = TF first / emmc = eMMC first)", "auto")
        require(priority in ("auto", "emmc"), "Unknown priority.")
    retire = None
    if src.kind == "TF" and dst.kind == "eMMC":
        if ask("Offer to format this TF AFTER booting eMMC? yes/no", "no") == "yes":
            require(bool(src.ident and dst.ident), "Missing device identity.")
            retire = dict(cid=src.ident, source=source_id, root=parts[-1].uid, emmc=dst.ident)
    stage("Counting files, links and data for rootfs")
    sizes["rootfs"] = usage(jobs["rootfs"], empty)
    stage("Checking capacity, metadata allowance and boot configuration")
    sufficient(parts, sizes)
    pause_progress()
    show_plan(src, dst, root, parts, sizes, ramtmp, retire, priority)
    if args.plan:
        print("  Plan only. No target changes.")
        return
    confirm("ERASE " + dst.path)
    stage("Rechecking source, destination identity, capacity and open devices")
    recheck(src, dst)
    nodes = partition(dst, parts)
    stage("Rechecking the new disk layout and device ownership")
    recheck(src, dst, layout=False)
    stage("Clearing obsolete loader bytes on the confirmed destination")
    write_extent(dst, LOADER_START, bytes(SEED-LOADER_START))
    format_partitions(nodes, sizes, work, priority)
    stage("Checking for new mounts or users of the formatted disk")
    recheck(src, dst, layout=False)
    stage("Mounting the new root filesystem")
    with contextlib.ExitStack() as target:
        dest = target.enter_context(mounted(nodes["rootfs"], work / "target", "rw"))
        copy_tree(jobs["rootfs"], dest, "System", sizes["rootfs"][0])
        stage("Preparing system directories and mount points")
        for name in ("boot", "tmp", "proc", "sys", "dev", "run"):
            folder = dest / name
            require(not folder.is_symlink(), "Unexpected target link.")
            folder.mkdir(exist_ok=True)
            folder.chmod(0o1777 if name == "tmp" else 0o755)
        if boot:
            stage("Mounting separate boot partition")
            target.enter_context(mounted(nodes["boot"], dest / "boot", "rw"))
        copy_tree(jobs["boot"], dest / "boot", "Boot", sizes["boot"][0])
        write_config(dest, parts, new_menu, fstab, retire)
        stage("Flushing filesystems to storage")
        os.sync()
        verify_critical(root, dest, new_menu, fstab)
        stage("Unmounting target filesystems")
    stage("Verifying the unmounted destination before enabling boot")
    if dst.kind == "eMMC":
        require(read_preference(nodes["b2d-seed"], work) == priority, "Boot preference read-back failed.")
    recheck(src, dst, layout=False)
    install_boot(dst, loader)
    stage("Final synchronization")
    os.sync()
    pause_progress()
    print("  Installed on", dst.describe(), "  |  Source retained.")
    if dst.kind == "eMMC":
        print("  Power off, remove the TF and test the new eMMC installation.")
        print("  Check the running disk and boot order with sudo set-boot status.")
    if retire:
        print("  After testing eMMC, run sudo install-system finish to review TF formatting.")


def verify_ticket(ticket, src, root_id, inventory):
    require(src.kind == "eMMC" and ticket["root"] == root_id and src.ident == ticket["emmc"]
            and src.ident and ticket["cid"], "Boot the verified destination eMMC first.")
    match = [d for d in inventory if d.kind == "TF" and d.ident == ticket["cid"]
             and any((p["partuuid"] or "").lower() == ticket["source"] for p in d.parts)]
    require(len(match) == 1, "Original TF identity or partition changed.")
    safe_target(src, match[0])
    return match[0]


def finish(work):
    stage("Checking successful eMMC boot, original card identity and mounts")
    require(STATE.is_file() and not STATE.is_symlink(), "No pending TF format request.")
    ticket = json.loads(STATE.read_text())
    items = disks()
    src, root_id = root_disk(items)
    require(Path("/var/lib/boot2deb/first-boot.done").is_file(), "Wait for first boot.")
    card = verify_ticket(ticket, src, root_id, items)
    part = Part("data", MIB, (card.size-MIB-33*SECTOR)//4096*4096)
    print("  Running from", src.describe())
    print("  ERASE TF    ", card.describe())
    for old in card.parts:
        print("  REMOVE      ", old["name"], human(old["size"]), clean(old["fstype"]))
    print(f"  NEW         {card.part(1)}  ext4  {human(part.size)}  label DATA")
    confirm("FORMAT " + card.path)
    stage("Rechecking the original TF and eMMC system")
    recheck(src, card)
    stage("Clearing old Rockchip loader signatures")
    write_extent(card, LOADER_START, bytes(SEED-LOADER_START))
    nodes = partition(card, [part])
    stage("Confirming the TF data layout")
    recheck(src, card, layout=False)
    stage("Creating the TF data filesystem")
    run("mkfs.ext4", "-q", "-m", "0", "-L", "DATA", nodes["data"])
    stage("Synchronizing and verifying the new TF filesystem")
    os.sync()
    require(run("blkid", "-p", "-s", "TYPE", "-o", "value", nodes["data"]) == "ext4", "Format check failed.")
    STATE.unlink()
    print("  TF formatted as DATA. eMMC retained.")


def remove_empty(folder):
    # Never recursively clean a disk that failed to unmount.
    for child in folder.iterdir():
        if child.is_dir() and not child.is_mount():
            child.rmdir()
    folder.rmdir()


def main():
    mode = sys.argv[1]
    parser = argparse.ArgumentParser(prog="set-boot" if mode == "boot" else "install-system")
    if mode == "boot":
        parser.add_argument("choice", nargs="?", choices=("status", "auto", "tf", "emmc"))
    else:
        parser.add_argument("action", nargs="?", choices=("install", "finish", "cancel"), default="install")
        parser.add_argument("--plan", action="store_true", help="review without changing the target")
        parser.add_argument("--scratch", type=Path, help="disk directory for unpacking a clean image")
    args = parser.parse_args(sys.argv[2:])
    require(os.geteuid() == 0 and sys.stdin.isatty(), "Open an interactive terminal and use sudo.")
    require(b"openailab,eaidk-310" in Path("/proc/device-tree/compatible").read_bytes().split(b"\0"),
            "This utility requires an EAIDK-310.")
    os.environ.update(PATH="/usr/sbin:/usr/bin:/sbin:/bin", LC_ALL="C")
    os.umask(0o077)
    with open("/run/eaidk-storage.lock", "w") as lock, contextlib.ExitStack() as stack:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stop = threading.Event()
        threading.Thread(target=heartbeat, args=(stop,), daemon=True).start()
        stack.callback(stop.set)
        work = Path(tempfile.mkdtemp(dir="/run", prefix="eaidk-"))
        stack.callback(remove_empty, work)
        try:
            if mode == "boot":
                boot_menu(work, args.choice)
            elif args.action == "install":
                install(args, work, stack)
            elif args.plan:
                raise ValueError("--plan applies only to install.")
            elif args.action == "finish":
                finish(work)
            else:
                confirm("CANCEL TF FORMAT")
                stage("Removing the pending TF format request")
                STATE.unlink(missing_ok=True)
                print("  Request cancelled. No disk was formatted.")
        finally:
            stage("Closing boot settings" if mode == "boot" else "Unmounting sources and releasing temporary resources")
    stage("Complete")
    pause_progress()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        if sys.argv[1] == "boot":
            sys.exit("\nStopped. Check the preference with sudo set-boot status.")
        sys.exit("\nStopped. If writes started, do not boot the destination.")
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError, lzma.LZMAError) as err:
        if sys.argv[1] == "boot":
            sys.exit(f"\nStopped: {err}")
        sys.exit(f"\nStopped: {err}\nKeep the source medium. Do not boot a partially written target.")

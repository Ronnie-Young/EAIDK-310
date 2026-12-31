"""Run with python3 -IB. Synthetic devices only, no privileged operations."""
import contextlib
import gzip
import hashlib
import io
import lzma
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "board/devices/eaidk-310/overlay/usr/local/lib/eaidk-310"))
import storage as s

M = s.MIB
MENU = """default l0
label l0
    linux /boot/vmlinuz-7.4
    initrd /boot/initrd.img-7.4
    fdt /boot/rk3328-eaidk-310.dtb-7.4
    append root=PARTUUID=old rw rootwait cma=128M
"""
FSTAB = "PARTUUID=old / ext4 errors=remount-ro 0 1\n"


def disk(kind, n, size=7818182656):
    return s.Disk(f"/dev/mmcblk{n}", kind, "mock", size, str(n)*32, str(n+1),
                  512, False, [], False)


class TestStorage(unittest.TestCase):
    def setUp(self):
        for name in ("subprocess.run", "subprocess.Popen", "os.sync"):
            self.enterContext(patch("storage." + name, side_effect=AssertionError("real operation")))
        self.tf = disk("TF", 0, 128*1024*M)
        self.emmc = disk("eMMC", 1)
        self.sizes = {"rootfs": (2*1024*M, 90000), "boot": (70*M, 30)}
        self.log = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_two_directions_and_boot_placement(self):
        for src, target in [(self.tf, self.emmc), (self.emmc, self.tf)]:
            s.safe_target(src, target)
            for boot in (0, 256):
                parts = s.layout(target.size, boot, 256, 512)
                s.sufficient(parts, self.sizes)
                self.assertEqual(parts[0].start, 15*M)
                self.assertEqual(parts[1].start, 16*M)
                self.assertEqual(parts[-1].role, "rootfs")
                self.assertEqual([p.role for p in parts if p.boot], ["boot" if boot else "rootfs"])
                self.assertTrue(all(a.start+a.size == b.start for a, b in zip(parts, parts[1:])))
                self.assertIn(target.size-parts[-1].start-parts[-1].size, range(33*512, 33*512+4096))
                self.assertEqual(len({p.uid for p in parts}), len(parts))
                self.assertIn('attrs="LegacyBIOSBootable"', parts[1 if boot else -1].spec())
                self.assertIn('attrs="63"', next(p for p in parts if p.role == "swap").spec())
                final = s.fstab_text(FSTAB, parts, 0)
                self.assertIn(parts[-1].uid, final)
                self.assertEqual("/boot " in final, bool(boot))
                self.assertIn("/tmp ", final)
                self.assertNotIn(" swap ", final)

    def test_capacity_and_unmanaged_mount(self):
        self.assertRaises(ValueError, s.sufficient, s.layout(1024*M), self.sizes)
        self.assertRaises(ValueError, s.layout, 256*M, 256)
        self.assertRaises(ValueError, s.layout, 2048*M, 0, 0, 5000)
        self.assertRaises(ValueError, s.fstab_text, FSTAB + "/dev/sda /home ext4 defaults 0 2", s.layout(8192*M), 0)
        self.assertIn("size=128M", s.fstab_text(FSTAB, s.layout(512*M), 128))
        self.assertEqual(s.parse_size("1GiB"), 1024)
        self.assertRaises(ValueError, s.parse_size, "-5M")

    def test_custom_mount_choices(self):
        boot = self.sizes["boot"]
        self.assertEqual(s.partition_config(False, boot), (0, 0, 0, 0))
        for inputs, expected in [
            (["auto", "ram:128M", "managed"], (176, 0, 0, 128)),
            (["root", "default", "512M"], (0, 0, 512, 0)),
            (["256M", "64M", "managed"], (256, 64, 0, 0)),
        ]:
            with patch.object(s, "ask", side_effect=inputs):
                self.assertEqual(s.partition_config(True, boot), expected)
            parts = s.layout(self.emmc.size, *expected[:3])
            s.sufficient(parts, self.sizes)
            mounts = s.fstab_text(FSTAB, parts, expected[3])
            self.assertEqual(" /boot ext4 " in mounts, bool(expected[0]))
            self.assertEqual(" /tmp ext4 " in mounts, bool(expected[1]))
            self.assertEqual(" /tmp tmpfs " in mounts, bool(expected[3]))
        self.assertGreater(s.recommended_boot_mib((160*M, 1)), s.recommended_boot_mib(boot))
        self.assertEqual(s.recommended_boot_mib((1, 1)), 128)

    def test_factory_layout_is_read_only(self):
        labels = ("uboot", "trust", "boot_linux", "rootfs")
        self.emmc.parts = [{"name": Path(self.emmc.part(i)).name, "partlabel": role}
                           for i, role in enumerate(labels, 1)]
        with patch.object(s, "disks", return_value=[self.tf, self.emmc]), \
                patch.object(s, "root_disk", return_value=(self.tf, "id")), \
                patch.object(s, "mounted") as mount, patch.object(s, "preference") as save:
            s.boot_menu(Path("/mock"), "status")
            self.assertIn("Factory-style eMMC", self.log.getvalue())
            self.assertIn("already on TF", self.log.getvalue())
            self.assertIn("sudo install-system --plan", self.log.getvalue())
            self.assertIn("erases the entire eMMC", self.log.getvalue())
            for choice in ("tf", "auto", "emmc"):
                self.assertRaisesRegex(ValueError, "No disk was changed", s.boot_menu, Path("/mock"), choice)
            mount.assert_not_called()
            save.assert_not_called()

    def test_seed_validation_and_tf_order(self):
        row = dict(name="mmcblk1p1", partlabel="b2d-seed", fstype="vfat", size=M, mountpoints=["/media/seed"])
        self.emmc.parts = [row]
        self.assertRaisesRegex(ValueError, "Unmount", s.device_seed, self.emmc)
        row["mountpoints"] = [None]
        with tempfile.TemporaryDirectory() as tmp, patch.object(s, "SYS", Path(tmp)), \
                patch.object(s, "disks", return_value=[self.tf, self.emmc]), \
                patch.object(s, "root_disk", return_value=(self.tf, "id")), \
                patch.object(s, "mounted", return_value=contextlib.nullcontext(Path(tmp))), \
                patch("builtins.input", return_value="SET tf"), patch.object(s.os, "sync"):
            start = Path(tmp) / row["name"] / "start"
            start.parent.mkdir()
            start.write_text("64")
            self.assertRaisesRegex(ValueError, "position", s.device_seed, self.emmc)
            start.write_text(str(s.SEED//512))
            flag = Path(tmp) / "EMMC.PRI"
            flag.touch()
            s.boot_menu(Path(tmp), "tf")
            self.assertFalse(flag.exists())
            self.assertIn("auto (TF first, then eMMC)", self.log.getvalue())
            with patch.object(s, "read_preference", side_effect=["emmc", "emmc"]):
                self.assertRaisesRegex(ValueError, "read-back failed", s.boot_menu, Path(tmp), "tf")

    def test_effective_boot_order(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s, "SYS", Path(tmp)), \
                patch.object(s, "root_disk", return_value=(self.emmc, "id")), \
                patch.object(s, "preference") as save:
            work = Path(tmp)
            folders = {}
            for disk in (self.tf, self.emmc):
                node = disk.part(1)
                name = Path(node).name
                disk.parts = [dict(name=name, partlabel="b2d-seed", fstype="vfat", size=M)]
                folders[node] = work / name
                folders[node].mkdir()
                (folders[node] / "start").write_text(str(s.SEED // 512))

            def mount(node, folder, options, fs):
                self.assertEqual((options, fs), ("ro", "vfat"))
                return contextlib.nullcontext(folders[node])

            def status(items):
                with patch.object(s, "disks", return_value=items), patch.object(s, "mounted", mount), \
                        contextlib.redirect_stdout(io.StringIO()) as log:
                    s.boot_menu(work, "status")
                    return log.getvalue()

            both = [self.emmc, self.tf]
            self.assertIn("No TF detected", status([self.emmc]))
            self.assertIn("auto (TF first, then eMMC)", status(both))
            (folders[self.emmc.part(1)] / "EMMC.PRI").touch()
            self.assertIn("With this card, eMMC first", status(both))
            (folders[self.tf.part(1)] / "RESCUE.TF").touch()
            self.assertIn("RESCUE.TF overrides eMMC", status(both))
            self.tf.parts[0]["mountpoints"] = ["/media/seed"]
            self.assertIn("TF override unknown", status(both))
            self.tf.parts = []
            self.assertIn("TF override unknown", status(both))
            save.assert_not_called()

    def test_extlinux_both_directions(self):
        text = s.menu_text(MENU, "new", True)
        self.assertNotIn("/boot/", text)
        self.assertIn("root=PARTUUID=new rw rootwait cma=128M", text)
        self.assertEqual(s.menu_text(text, "old", False), MENU)
        self.assertRaises(ValueError, s.menu_text, MENU.replace("rootwait", ""), "x", True)

    def test_protected_media(self):
        self.assertRaises(ValueError, s.safe_target, self.tf, self.tf)
        for key, value in [("busy", True), ("ro", True), ("sector", 4096), ("sequence", ""), ("ident", "")]:
            with patch.object(self.emmc, key, value):
                self.assertRaises(ValueError, s.safe_target, self.tf, self.emmc)
        with patch.object(s, "disks", return_value=[self.tf, disk("eMMC", 2)]), \
             patch.object(s, "root_disk", return_value=(self.tf, "root")):
            self.assertRaises(ValueError, s.recheck, self.tf, self.emmc)
        with patch("storage.os.open", side_effect=AssertionError):
            self.assertRaises(ValueError, s.write_extent, self.emmc, 0, b"a")

    def test_deferred_format(self):
        self.tf.parts = [{"partuuid": "start"}]
        ids = dict(cid=self.tf.ident, source="start", root="new", emmc=self.emmc.ident)
        args = (self.emmc, "new", [self.tf, self.emmc])
        self.assertIs(s.verify_ticket(ids, *args), self.tf)
        for key in ids:
            self.assertRaises(ValueError, s.verify_ticket, {**ids, key: "mismatch"}, *args)
        self.tf.busy = True
        self.assertRaises(ValueError, s.verify_ticket, ids, *args)
        self.assertRaises(ValueError, s.verify_ticket, ids, self.tf, "start", [self.tf])

    def test_plan_confirmation_and_copy_failure(self):
        for mode in ("plan", "decline", "copy failed"):
            with self.subTest(mode=mode), contextlib.ExitStack() as stack:
                temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
                source = temp / "simulated"
                for item, data in [(s.SCRIPT, "# mock"), (s.IMAGE_RECORD, "IMAGE_VERSION=84.2\n"),
                                   ("etc/fstab", FSTAB), ("boot/mk_extlinux", "x"),
                                   ("boot/extlinux/extlinux.conf", MENU)]:
                    path = source / item
                    path.parent.mkdir(exist_ok=True, parents=True)
                    path.write_text(data)
                def stub(name, **kwargs):
                    return stack.enter_context(patch.object(s, name, **kwargs))
                stub("disks", return_value=[self.tf, self.emmc])
                stub("root_disk", return_value=(self.tf, "root"))
                stub("ask", side_effect=["2", "/file.img.xz", "1", "1", "auto", "no"])
                stub("image_source", return_value=(source, "test.img"))
                stub("boot_bytes", return_value=b"test")
                stub("validate_boot")
                stub("usage", side_effect=[self.sizes["boot"], self.sizes["rootfs"]])
                gate = stack.enter_context(patch("builtins.input", return_value=(
                    "ERASE /dev/mmcblk1" if mode == "copy failed" else "no")))
                stub("recheck")
                write = stub("partition", return_value={"rootfs": "test"})
                stub("write_extent")
                stub("format_partitions")
                stub("mounted", return_value=contextlib.nullcontext(temp))
                stub("copy_tree", side_effect=ValueError("Interrupted"))
                boot = stub("install_boot")
                args = s.argparse.Namespace(scratch=None, plan=mode == "plan")
                if args.plan:
                    s.install(args, temp, stack)
                    gate.assert_not_called()
                    self.assertIn("Source image #84.2", self.log.getvalue())
                    self.assertIn("auto (TF first, then eMMC)", self.log.getvalue())
                    self.assertIn("keep unchanged", self.log.getvalue())
                elif mode == "decline":
                    self.assertRaises(KeyboardInterrupt, s.install, args, temp, stack)
                else:
                    self.assertRaisesRegex(ValueError, "Interrupted", s.install, args, temp, stack)
                self.assertEqual(write.called, mode == "copy failed")
                boot.assert_not_called()
                self.assertIn("WRITE PLAN", self.log.getvalue())

    def test_release_checksums_by_run_and_attempt(self):
        with tempfile.TemporaryDirectory() as folder:
            temp = Path(folder)
            image = temp / "eaidk-310-build-52.2-debian-13-desktop-arm64-linux-v7.4.1.img.gz"
            image.touch()
            record = f"{'a'*64}  {image.name}\n"
            for wrong in ("SHA256SUMS", "SHA256SUMS-build-53.2.txt", "SHA256SUMS-build-52.1.txt"):
                (temp / wrong).write_text(record)
            self.assertRaises(ValueError, s.image_checksum, image)
            # A later publish can include this image unchanged.
            retry = temp / "SHA256SUMS-build-52.3.txt"
            retry.write_text(record.replace("-desktop-", "-lite-"))
            self.assertRaises(ValueError, s.image_checksum, image)
            retry.write_text(record)
            self.assertEqual(s.image_checksum(image), "a"*64)
            (temp / "SHA256SUMS-build-52.2.txt").write_text(record)
            self.assertEqual(s.image_checksum(image), "a"*64)
            retry.write_text(f"{'b'*64}  {image.name}\n")
            self.assertRaises(ValueError, s.image_checksum, image)
            retry.write_text(record * 2)
            self.assertRaises(ValueError, s.image_checksum, image)

    def test_fresh_image_checksum_and_layout(self):
        for ext, compressor in [("xz", lzma), ("gz", gzip)]:
            with self.subTest(ext=ext), contextlib.ExitStack() as stack:
                temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
                file = temp / ("eaidk-310-build-52.1-ubuntu-26.04-lite-arm64-linux-v7.4.img." + ext)
                file.write_bytes(compressor.compress(b"sample text"))
                sums = temp / "SHA256SUMS-build-52.2.txt"
                sums.write_text(f"{'0'*64}  {file.name}\n")
                self.assertRaises(ValueError, s.image_source, file, None, temp, stack)
                sums.write_text(f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.name}\n")
                table = {"partitiontable": {"label": "gpt", "sectorsize": 512, "partitions": [
                    {"start": 30720}, {"start": 32768, "size": 100, "name": "rootfs"}]}}
                stack.enter_context(patch.object(s, "mounted", return_value=contextlib.nullcontext(temp)))
                stack.enter_context(patch.object(s, "run", side_effect=["ext4", s.json.dumps(table)]))
                _, raw = s.image_source(file, None, temp, stack)
                self.assertEqual(raw.read_bytes(), b"sample text")

    def test_legacy_release_checksum(self):
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder) / "eaidk-310-ubuntu-26.04-lite-arm64-linux-v7.4.img.xz"
            image.touch()
            (image.parent / "SHA256SUMS").write_text(f"{'a'*64}  {image.name}\n")
            self.assertEqual(s.image_checksum(image), "a"*64)

    def test_boot_preference_and_progress(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(s.os, "sync"):
            seed = Path(temp)
            s.preference(seed, "emmc")
            self.assertTrue((seed / "EMMC.PRI").exists())
            s.preference(seed, "auto")
            self.assertFalse((seed / "EMMC.PRI").exists())
            with patch.object(Path, "stat", side_effect=OSError("unreadable")):
                self.assertRaisesRegex(OSError, "unreadable", s.has_marker, seed / "EMMC.PRI")
        meter = s.Meter("System", 10000)
        meter.update(5000)
        meter.update(10000, True)
        self.assertRegex(self.log.getvalue(), re.compile(r"50%.*?/s.*?ETA.*?Total.*?100%", re.S))

    def test_configuration_and_readback(self):
        for split in (False, True):
            with tempfile.TemporaryDirectory() as folder:
                src, dest = Path(folder) / "source", Path(folder) / "target"
                parts = s.layout(self.emmc.size, 256 if split else 0, 0, 512 if split else 0)
                menu = s.menu_text(MENU, parts[-1].uid, split)
                fstab = s.fstab_text(FSTAB, parts, 128)
                files = [s.SCRIPT, "usr/local/bin/install-system", "usr/local/bin/set-memory",
                         "usr/local/bin/set-boot", "usr/lib/boot2deb/first-boot",
                         "boot/vmlinuz-7.4", "boot/initrd.img-7.4", "boot/rk3328-eaidk-310.dtb-7.4"]
                for directory in (src, dest):
                    for name in files + ["etc/fstab", "boot/extlinux/extlinux.conf"]:
                        path = directory / name
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(name)
                (dest / "var/lib").mkdir(parents=True)
                conf = dest / "etc/eaidk-memory.conf"
                conf.write_text("mode=writeback\napproved=old-id\n")
                ticket = {"root": parts[-1].uid}
                s.write_config(dest, parts, menu, fstab, ticket)
                s.verify_critical(src, dest, menu, fstab)
                (src / s.IMAGE_RECORD).write_text("IMAGE_VERSION=84.2\n")
                (dest / s.IMAGE_RECORD).write_text("IMAGE_VERSION=84.1\n")
                self.assertRaisesRegex(ValueError, "Read-back mismatch for etc/eaidk-release",
                                       s.verify_critical, src, dest, menu, fstab)
                (dest / s.IMAGE_RECORD).write_text("IMAGE_VERSION=84.2\n")
                s.verify_critical(src, dest, menu, fstab)
                self.assertNotIn("approved=", conf.read_text())
                if split:
                    self.assertIn("mode=hybrid", conf.read_text())
                    self.assertEqual((dest / "etc/eaidk-swap.partuuid").read_text().strip(), parts[-2].uid)
                else:
                    self.assertEqual(conf.read_text(), "mode=zram\n")
                self.assertEqual(s.json.loads((dest / "var/lib/eaidk-310/retire-tf.json").read_text()), ticket)
                (dest / "boot/initrd.img-7.4").write_text("damaged")
                self.assertRaisesRegex(ValueError, "Read-back mismatch", s.verify_critical, src, dest, menu, fstab)

    def test_file_count_and_progress_stream(self):
        stats = "Number of files: 18,231 (reg: 40)\nTotal file size: 2000000 bytes\n"
        with patch.object(s, "run", return_value=stats):
            args = s.copy_args(Path("/"), False)
            self.assertEqual(s.usage(args, "/empty"), (2000000, 18231))
            self.assertIn("--exclude=/run", args)
            self.assertIn("--exclude=/var/lib/eaidk-memory/swapfile", args)
        with patch("storage.subprocess.Popen") as spawn:
            proc = spawn.return_value.__enter__.return_value
            proc.stdout = io.StringIO("\r  1,000,000  50%   1.0MB/s   0:00:01\r", newline=None)
            proc.wait.return_value = 0
            s.copy_tree(args, "/synthetic", "System", 2000000)
            self.assertIn("50%", self.log.getvalue())
            self.assertIn("100%", self.log.getvalue())

    def test_loader_written_last_and_in_order(self):
        blob = bytearray(s.SEED - s.LOADER_START)
        with patch.object(s, "write_extent") as io_mock:
            s.install_boot(self.emmc, blob)
        self.assertEqual([c.args[1] for c in io_mock.call_args_list], [8*M, s.LOADER_START])
        self.assertIn("first-stage loader", self.log.getvalue())


if __name__ == "__main__":
    unittest.main()

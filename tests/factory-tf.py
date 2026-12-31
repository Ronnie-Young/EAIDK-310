"""Exercise the conversion safeguards only on synthetic regular files."""
import copy
import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("factory_tf", Path(__file__).resolve().parents[1] / "ci/factory-tf.py")
f = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f)
M = f.MIB


class TestTF(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.image = self.folder / "copy.img"
        self.table = {"id": "mock", "partitions": [
            {"name": "b2d-seed", "start": 30720, "size": 2048},
            {"name": "rootfs", "start": 32768, "size": 20480},
        ]}
        self.prefix = bytearray(16*M)
        self.prefix[32768:32772] = b"IDB!"
        self.prefix[8*M:8*M+4] = b"\xd0\x0d\xfe\xed"
        self.prefix[15*M:15*M+4] = b"FAT!"
        self.blobs = {"trust": b"TEST-TRUST", "uboot": b"TEST-UBOOT"}

    def test_reservations(self):
        f.validate(self.table, self.prefix)
        for offset in (4*M, 8*M-1, 11*M, 15*M-1):
            self.prefix[offset] = 1
            self.assertRaisesRegex(ValueError, "Occupied", f.validate, self.table, self.prefix)
            self.prefix[offset] = 0
        self.table["partitions"][1]["start"] = 16384
        self.assertRaisesRegex(ValueError, "layout", f.validate, self.table, self.prefix)
        self.assertRaisesRegex(ValueError, "regular", f.gpt, self.folder)

    def test_no_overwrite(self):
        self.image.write_bytes(self.prefix + b"root-files")
        updated = copy.deepcopy(self.table)
        updated["partitions"].extend([{"name": "uboot", "start": 8192, "size": 8192},
                                      {"name": "trust", "start": 22528, "size": 8192}])
        with patch.object(f, "gpt", side_effect=[self.table, updated]), \
                patch.object(f, "run", return_value="No problems found"):
            f.add_boot_partitions(self.image, self.table, self.prefix, self.blobs)
        expected = self.prefix + b"root-files"
        for name, offset in (("uboot", 4*M), ("trust", 11*M)):
            payload = self.blobs[name]
            expected[offset:offset+len(payload)] = payload
        self.assertEqual(self.image.read_bytes(), expected)

    def test_size_and_identity(self):
        self.image.write_bytes(self.prefix)
        with patch.object(f, "gpt", return_value=self.table), patch.object(f, "run") as run:
            oversized = dict(self.blobs, uboot=b"x" * (4*M+1))
            self.assertRaisesRegex(ValueError, "Invalid uboot", f.add_boot_partitions,
                                   self.image, self.table, self.prefix, oversized)
            run.assert_not_called()
            self.assertRaisesRegex(ValueError, "entries changed", f.add_boot_partitions,
                                   self.image, self.table, self.prefix, self.blobs)
        self.assertEqual(self.image.read_bytes(), self.prefix)

    def test_packaging_uses_bootloader_dtb_and_fit_address(self):
        rkbin = self.folder / "rkbin"
        (rkbin / "RKTRUST").mkdir(parents=True)
        (rkbin / "bin").mkdir()
        spec = f.tomllib.loads(Path("ubuntu/26.04/recipes/eaidk-310/resolute.lock").read_text())
        bl31, digest = spec["blobs"]["atf"].split("@sha256:")
        (rkbin / "RKTRUST/RK3328TRUST.ini").write_text(
            f"[BL31_OPTION]\nSEC=1\nPATH=bin/rk33/{bl31}\n[BL32_OPTION]\nSEC=1\n[OUTPUT]\nPATH=trust.img\n")

        def fake(tool, *args, cwd=None):
            if tool == "fdtget":
                if args[0] == "-l":
                    return "u-boot\natf-1\nfdt-1"
                if args[-1] == "type":
                    return "standalone" if args[-2] == "/images/u-boot" else "flat_dt"
                return {"default": "config-1", "fdt": "fdt-1", "compression": "none",
                        "load": "800000", "entry": "800000", "arch": "arm64",
                        "compatible": "openailab,eaidk-310 rockchip,rk3328"}[args[-1]]
            if tool == "dumpimage":
                args[5].write_bytes({"0": b"loader", "2": b"control-dtb"}[args[3]])
            elif tool.name == "loaderimage":
                self.assertEqual(args[-1], "0x800000")
                self.assertEqual((cwd / args[2]).read_bytes(), b"loadercontrol-dtb")
                (cwd / args[3]).write_bytes(self.blobs["uboot"])
            elif tool.name == "trust_merger":
                self.assertIn("[BL31_OPTION]\nSEC=1", (cwd / args[0]).read_text())
                self.assertIn("[BL32_OPTION]\nSEC=0", (cwd / args[0]).read_text())
                (cwd / "trust.img").write_bytes(self.blobs["trust"])
            else:
                self.fail("Unexpected tool")

        with patch.object(f, "run", side_effect=fake), patch.object(f, "sha", return_value=digest):
            self.assertEqual(f.payloads(self.folder, self.prefix, rkbin), self.blobs)

    @unittest.skipUnless(shutil.which("sgdisk") and shutil.which("sfdisk"), "Linux GPT tools required")
    def test_real_gpt_and_first_boot_growth(self):
        with self.image.open("xb") as target:
            target.truncate(64*M)
        f.run("sgdisk", "--clear", "--new=1:30720:32767", "--change-name=1:b2d-seed",
              "--new=2:32768:0", "--change-name=2:rootfs", "--attributes=2:set:2", self.image)
        with self.image.open("r+b") as target:
            target.seek(32768)
            target.write(self.prefix[32768:])
        with self.image.open("rb") as source:
            prefix = source.read(16*M)
        f.add_boot_partitions(self.image, f.gpt(self.image), prefix, self.blobs)
        f.check_growth(self.image)


if __name__ == "__main__":
    unittest.main()

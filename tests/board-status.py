"""Exercise the SSH summary and the two GPIO indicators on a synthetic board."""
import contextlib
import importlib.machinery
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

OVERLAY = Path(__file__).resolve().parents[1] / "board/devices/eaidk-310/overlay"
loader = importlib.machinery.SourceFileLoader("board_status", str(OVERLAY / "usr/local/bin/board-status"))
status = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(status)


class BoardTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(status, "SYS", root / "sys"))
        self.enterContext(patch.object(status, "PROC", root / "proc"))
        self.enterContext(patch.object(status, "RELEASE", root / "etc/eaidk-release"))
        self.port = status.SYS / "bus/platform/devices/ff550000.ethernet/net/end0"

    @staticmethod
    def write(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_image_versions(self):
        commit = "a7b9" * 10
        for os_id, version in (("ubuntu", "26.04"), ("debian", "13")):
            for edition in ("desktop", "lite"):
                url = "https://github.com/example/board/actions/runs/123"
                self.write(status.RELEASE, f"IMAGE_VERSION=84.2\nID={os_id}\nVERSION_ID={version}\n"
                           f"VARIANT_ID={edition}\nGIT_COMMIT={commit}\nBUILD_URL={url}\n"
                           "KERNEL=v7.4\nTRIM_KERNEL=false\n")
                with self.subTest(os_id=os_id, edition=edition), \
                        patch.object(status, "ethernet", side_effect=AssertionError("unexpected network query")), \
                        patch.object(status.platform, "freedesktop_os_release", return_value={"PRETTY_NAME": "Newer OS"}), \
                        contextlib.redirect_stdout(io.StringIO()) as log:
                    status.main(version_only=True)
                    for expected in (f"#84.2  |  {os_id.title()} {version} {edition.title()}", commit,
                                     url, "v7.4", "Newer OS", status.os.uname().release):
                        self.assertIn(expected, log.getvalue())

    def test_legacy_and_invalid_records(self):
        for record in (None, "IMAGE_VERSION=bad\nGIT_COMMIT=unknown\n"):
            if record is not None:
                self.write(status.RELEASE, record)
            with contextlib.redirect_stdout(io.StringIO()) as log:
                status.main(version_only=True)
                self.assertIn("build number unavailable", log.getvalue())
                self.assertIn(status.os.uname().release, log.getvalue())

    def test_leds(self):
        self.write(self.port / "carrier", "1")
        leds = status.SYS / "class/leds"
        for name in ("green:lan", "yellow:lan"):
            self.write(leds / name / "trigger", "none")
        script = (OVERLAY / "usr/local/lib/eaidk-310/lan-leds").read_text()
        self.assertIn("sys=/sys\nmodprobe ledtrig-netdev", script)
        script = script.replace("sys=/sys\nmodprobe ledtrig-netdev", 'sys="$1"')
        for interface in ("end0", "eth0"):
            if interface != self.port.name:
                self.port = self.port.rename(self.port.with_name(interface))
            subprocess.run(["sh", "-c", script, "test", status.SYS], check=True, capture_output=True)
            for name, flags in [("green:lan", ["1", "0", "0"]), ("yellow:lan", ["0", "1", "1"])]:
                actual = [(leds / name / key).read_text().strip()
                          for key in ("trigger", "device_name", "link", "rx", "tx")]
                self.assertEqual(actual, ["netdev", interface] + flags)

    def test_board(self):
        self.write(status.PROC / "cpuinfo", "processor: 0\nmodel name: RK3228H Cortex-A53")
        self.write(status.PROC / "meminfo", "MemTotal: 1024000 kB\nMemAvailable: 819200 kB\n"
                   "SwapTotal: 512000 kB\nSwapFree: 512000 kB\n")
        self.write(status.PROC / "uptime", "527.87 201.02")
        self.write(status.PROC / "loadavg", "0.11 0.10 0.13 1/24 700")
        self.write(status.SYS / "class/thermal/thermal_zone0/type", "soc-thermal")
        self.write(status.SYS / "class/thermal/thermal_zone0/temp", "34000")
        self.write(self.port / "carrier", "1")
        self.write(self.port / "speed", "100")
        self.write(status.SYS / "dev/block/device/type", "SD")
        root = "3 1 179:2 / / rw - ext4 /dev/mmcblk0p2 rw\n"
        table = status.PROC / "self/mountinfo"
        self.write(table, root)
        ip = b'[{"addr_info":[{"scope":"global","local":"192.0.2.8"}]}]'
        with patch.object(status.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, ip)), \
                patch.object(status.os, "statvfs") as stat, contextlib.redirect_stdout(io.StringIO()) as log:
            stat.return_value.f_frsize = 4096
            stat.return_value.f_blocks = 32768
            stat.return_value.f_bavail = 8192
            status.main()
            for expected in ("RK3228H", "34.0 C", "0d 00:08", "0.11 0.10 0.13", "200 MiB",
                             "end0  192.0.2.8", "100 Mb/s", "TF /dev/mmcblk0p2", "32 MiB free",
                             "/boot on root", "/tmp on root"):
                self.assertIn(expected, log.getvalue())
            self.write(table, root + "4 3 0:35 / /tmp rw - tmpfs tmpfs rw\n"
                       "5 3 179:4 / /boot rw - ext4 /dev/mmcblk0p4 rw\n")
            mounts = status.storage()[1]
            self.assertIn("/tmp tmpfs 128 MiB", mounts)
            self.assertIn("/boot /dev/mmcblk0p4 ext4", mounts)

    def test_offline(self):
        with patch.object(status.subprocess, "run", side_effect=AssertionError("unexpected ip call")):
            self.assertIn("unavailable", status.ethernet())
            self.write(self.port / "carrier", "0")
            self.assertIn("no link", status.ethernet())
            self.assertIn("unavailable", status.storage()[0])
        self.write(self.port / "carrier", "1")
        with patch.object(status.subprocess, "run", side_effect=subprocess.TimeoutExpired("ip", 1)):
            self.assertIn("IPv4 unavailable", status.ethernet())


if __name__ == "__main__":
    unittest.main()

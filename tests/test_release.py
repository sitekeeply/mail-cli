import hashlib
import importlib.util
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from mail_config import VERSION

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("builder", ROOT / "packaging/build_release.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = Path(tmp.name)

    def test_portable_archives_are_binary_only(self):
        for filename in (
            "mail-cli",
            "mail-cli-mcp",
            "mail-cli.exe",
            "mail-cli-mcp.exe",
            "mail-cli-gui.exe",
            "mail-cli.ico",
            "mail_cli.py",
            "accounts.json",
            "env",
        ):
            (self.temp / filename).write_bytes(b"fixture")
        with patch.object(builder, "BIN", self.temp):
            for target in builder.TARGETS:
                with self.subTest(target=target):
                    path = self.temp / builder.asset_names(target)[0]
                    builder.portable(target, path)
                    folder = f"mail-cli-v{VERSION}-{target}"
                    names = {"VERSION", "env.example", "README.md", "README.zh-CN.md"}
                    if target.startswith("windows"):
                        names.update(["install.ps1", "mail-cli.exe", "mail-cli-mcp.exe", "mail-cli-gui.exe", "mail-cli.ico"])
                        with zipfile.ZipFile(path) as archive:
                            files = archive.namelist()
                    else:
                        names.update(["install.sh", "mail-cli", "mail-cli-mcp"])
                        with tarfile.open(path) as archive:
                            files = archive.getnames()
                            for cmd in ("install.sh", "mail-cli", "mail-cli-mcp"):
                                self.assertTrue(archive.getmember(f"{folder}/{cmd}").mode & 0o111)
                    self.assertCountEqual(files, [f"{folder}/{name}" for name in names])

    def test_full_release_requires_every_unique_asset(self):
        names = [name for target in builder.TARGETS for name in builder.asset_names(target)]
        self.assertEqual(len(set(names)), 13)
        for name in names:
            (self.temp / name).write_bytes(name.encode())
        with patch.object(sys, "argv", ["builder", "--checksums", str(self.temp)]):
            builder.main()
            sums = (self.temp / "SHA256SUMS").read_text()
            for name in names:
                self.assertIn(f"{hashlib.sha256(name.encode()).hexdigest()}  {name}\n", sums)
            (self.temp / names[0]).unlink()
            with self.assertRaises(SystemExit), patch("sys.stderr"):
                builder.main()

    def test_host_mismatch_never_builds(self):
        with (
            patch.object(builder, "host_target", return_value="macos-arm64"),
            patch.object(builder, "freeze") as freeze,
            patch.object(sys, "argv", ["builder", "--target", "windows-x64"]),
            patch("sys.stderr"),
            self.assertRaises(SystemExit),
        ):
            builder.main()
        freeze.assert_not_called()

    def test_wrong_program_format_or_architecture_fails(self):
        headers = {
            "macos-arm64": bytes.fromhex("cf fa ed fe 0c 00 00 01"),
            "macos-x64": bytes.fromhex("cf fa ed fe 07 00 00 01"),
            "linux-arm64": b"\x7fELF\x02\x01".ljust(18, b"\0") + b"\xb7\0",
            "linux-x64": b"\x7fELF\x02\x01".ljust(18, b"\0") + b"\x3e\0",
            "windows-arm64": b"MZ".ljust(60, b"\0") + b"\x40\0\0\0PE\0\0\x64\xaa",
            "windows-x64": b"MZ".ljust(60, b"\0") + b"\x40\0\0\0PE\0\0\x64\x86",
        }
        path = self.temp / "header"
        for target, data in headers.items():
            path.write_bytes(data.ljust(128, b"\0"))
            for expected in builder.TARGETS:
                if expected == target:
                    builder.verify_binary(path, expected)
                else:
                    with self.assertRaises(ValueError):
                        builder.verify_binary(path, expected)

    def test_msi_contains_only_native_programs(self):
        root = ElementTree.parse(ROOT / "packaging/mail-cli.wxs")
        self.assertEqual(root.findall(".//{*}CustomAction"), [])
        gui = root.find(".//{*}Shortcut")
        self.assertEqual(gui.attrib["Directory"], "DesktopFolder")
        self.assertEqual(gui.attrib["Advertise"], "yes")
        gui_file = root.find(".//{*}File[@Id='MailGui']")
        self.assertIsNotNone(gui_file.find("{*}Shortcut"))
        files = root.findall(".//{*}File")
        self.assertCountEqual(
            [file.attrib["Source"].split("\\")[-1] for file in files], ["mail-cli.exe", "mail-cli-mcp.exe", "mail-cli-gui.exe", "mail-cli.ico"]
        )

    @unittest.skipIf(os.name == "nt", "POSIX installer")
    def test_install_is_offline_idempotent_and_keeps_settings(self):
        source = self.temp / "source"
        source.mkdir()
        install = source / "install.sh"
        install.write_bytes((ROOT / "install.sh").read_bytes())
        home = self.temp / "home with spaces"
        settings = home / ".config/mail-cli/env"
        settings.parent.mkdir(parents=True)
        settings.write_bytes(b"untouched")
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
        result = subprocess.run(["bash", install], env=env, capture_output=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((home / ".local/bin").exists())
        for contents in (b"first build", b"replacement"):
            for name in builder.PROGRAMS:
                (source / name).write_bytes(contents)
            subprocess.run(["bash", install], env=env, check=True, capture_output=True)
            for name in builder.PROGRAMS:
                installed = home / ".local/bin" / name
                self.assertEqual(installed.read_bytes(), contents)
                self.assertTrue(os.access(installed, os.X_OK))
            self.assertEqual(settings.read_bytes(), b"untouched")

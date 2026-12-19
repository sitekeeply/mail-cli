#!/usr/bin/env python3
"""Freeze both entry points on the target host, then package an explicit file list."""

import argparse
import hashlib
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
DIST = ROOT / "dist"
BIN = DIST / "bin"
VERSION = (ROOT / "VERSION").read_text(encoding="ascii").strip()
TARGETS = ("linux-x64", "linux-arm64", "macos-x64", "macos-arm64", "windows-x64", "windows-arm64")
PROGRAMS = {"mail-cli": "mail_cli.py", "mail-cli-mcp": "mail_mcp.py"}


def host_target():
    system = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}.get(platform.system())
    arch = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(
        platform.machine().lower()
    )
    target = f"{system}-{arch}"
    if target not in TARGETS or sys.maxsize <= 2**32:
        raise SystemExit(f"unsupported build host: {platform.system()} {platform.machine()}")
    return target


def asset_names(target):
    stem = f"mail-cli-v{VERSION}-{target}"
    if target.startswith("linux-"):
        deb, rpm = ("amd64", "x86_64") if target.endswith("x64") else ("arm64", "aarch64")
        return [f"{stem}.tar.gz", f"mail-cli_{VERSION}_{deb}.deb", f"mail-cli-{VERSION}-1.{rpm}.rpm"]
    if target == "windows-x64":
        return [f"{stem}.zip", f"mail-cli-{VERSION}-x64.msi"]
    if target.startswith("macos-"):
        return [f"{stem}.tar.gz", f"{stem}.pkg"]
    return [f"{stem}.zip"]


def verify_binary(path, target):
    """Check the actual machine type, even on hosts that can emulate another CPU."""
    system, arch = target.split("-")
    with path.open("rb") as stream:
        header = stream.read(64)
        if len(header) < 64:
            raise ValueError(f"truncated executable: {path}")
        if system == "windows":
            # IMAGE_FILE_HEADER follows the PE signature at the DOS e_lfanew offset.
            stream.seek(struct.unpack_from("<I", header, 60)[0])
            pe = stream.read(6)
            machine = 0x8664 if arch == "x64" else 0xAA64
            valid = header.startswith(b"MZ") and pe == struct.pack("<4sH", b"PE\0\0", machine)
        elif system == "linux":
            machine = 62 if arch == "x64" else 183
            valid = (
                header.startswith(b"\x7fELF\x02\x01") and struct.unpack_from("<H", header, 18)[0] == machine
            )
        else:
            cpu = 0x01000007 if arch == "x64" else 0x0100000C
            valid = header.startswith(struct.pack("<II", 0xFEEDFACF, cpu))
    if not valid:
        raise ValueError(f"{path} is not a {target} executable")


def freeze(*, dest=BIN, onefile=True):
    import certifi  # Builder only. The executable loads the bundled PEM using ssl.

    BUILD.mkdir(exist_ok=True)
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(certifi.where(), BUILD / "cacert.pem")
    # Remove debug symbols from the builder's copies of ELF libraries before freezing.
    # Stripping the final onefile executable would destroy its appended archive.
    platform_options = ["--strip"] if sys.platform == "linux" else []
    programs = dict(PROGRAMS)
    if os.name == "nt":
        programs["mail-cli-gui"] = "mail_gui.py"
        shutil.copyfile(ROOT / "packaging/mail-cli.ico", dest / "mail-cli.ico")
    for name, entry in programs.items():
        subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--onefile" if onefile else "--onedir",
                "--noconfirm",
                "--noupx",
                *platform_options,
                *(["--noconsole", "--icon", str(ROOT / "packaging/mail-cli.ico")] if name.endswith("-gui") else []),
                "--clean",
                "--log-level",
                "WARN",
                "--name",
                name,
                "--specpath",
                str(BUILD),
                "--workpath",
                str(BUILD / "pyinstaller"),
                "--distpath",
                str(dest),
                "--add-data",
                f"{ROOT / 'VERSION'}:.",
                "--add-data",
                f"{BUILD / 'cacert.pem'}:.",
                str(ROOT / entry),
            ],
            cwd=ROOT,
            check=True,
        )
        filename = name + (".exe" if os.name == "nt" else "")
        verify_binary((dest if onefile else dest / name) / filename, host_target())


def portable(target, output):
    windows = target.startswith("windows-")
    files = [BIN / (name + (".exe" if windows else "")) for name in PROGRAMS]
    if windows:
        files += [BIN / "mail-cli-gui.exe", BIN / "mail-cli.ico"]
    files += [ROOT / "README.md", ROOT / "README.zh-CN.md", ROOT / "VERSION", ROOT / "env.example"]
    files += [ROOT / "packaging/install.ps1" if windows else ROOT / "install.sh"]
    folder = f"mail-cli-v{VERSION}-{target}"
    if windows:
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                archive.write(path, f"{folder}/{path.name}")
    else:
        with tarfile.open(output, "w:gz") as archive:
            for path in files:
                info = archive.gettarinfo(str(path), f"{folder}/{path.name}")
                info.uid = info.gid = 0
                info.uname = info.gname = "root"
                info.mode = 0o755 if path.name in PROGRAMS or path.name == "install.sh" else 0o644
                with path.open("rb") as stream:
                    archive.addfile(info, stream)


def linux_packages(target, deb, rpm):
    arch = "amd64" if target.endswith("x64") else "arm64"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        pkg = root / "deb"
        (pkg / "DEBIAN").mkdir(parents=True)
        (pkg / "usr/bin").mkdir(parents=True)
        (root / "SOURCES").mkdir()
        for name in PROGRAMS:
            shutil.copy2(BIN / name, pkg / "usr/bin" / name)
            shutil.copy2(BIN / name, root / "SOURCES" / name)
        (pkg / "DEBIAN/control").write_text(
            f"Package: mail-cli\nVersion: {VERSION}\nArchitecture: {arch}\n"
            "Section: mail\nPriority: optional\nMaintainer: sitekeeply\n"
            "Description: Standalone multi-account mail CLI and MCP server\n",
            encoding="ascii",
        )
        subprocess.run(["dpkg-deb", "--build", "--root-owner-group", pkg, deb], check=True)
        subprocess.run(
            [
                "rpmbuild",
                "-bb",
                "--define",
                f"_topdir {root}",
                "--define",
                f"mail_version {VERSION}",
                ROOT / "packaging/mail-cli.spec",
            ],
            check=True,
        )
        (rpm_file,) = (root / "RPMS").glob(f"*/{rpm.name}")
        shutil.copy2(rpm_file, rpm)


def macos_pkg(output):
    # Fixed runtime locations avoid rechecking extracted libraries on every launch.
    with tempfile.TemporaryDirectory() as tmp:
        # pkgbuild records the root mode too. Keep the private staging parent out of the payload.
        root = Path(tmp) / "usr-local"
        root.mkdir()
        root.chmod(0o755)
        freeze(dest=root / "lib/mail-cli", onefile=False)
        (root / "bin").mkdir()
        for name in PROGRAMS:
            (root / "bin" / name).symlink_to(f"../lib/mail-cli/{name}/{name}")
        subprocess.run(
            [
                "pkgbuild",
                "--root",
                root,
                "--install-location",
                "/usr/local",
                "--identifier",
                "com.sitekeeply.mail-cli",
                "--version",
                VERSION,
                "--ownership",
                "recommended",
                output,
            ],
            check=True,
        )


def windows_msi(output):
    # WiX 3 is installed on the Windows x64 build runner.
    def wix(tool):
        return shutil.which(tool) or Path(os.environ["WIX"]) / "bin" / f"{tool}.exe"

    obj = BUILD / "mail-cli.wixobj"
    subprocess.run(
        [
            wix("candle"),
            "-nologo",
            "-arch",
            "x64",
            f"-dVersion={VERSION}",
            f"-dBinDir={BIN}",
            "-out",
            obj,
            ROOT / "packaging/mail-cli.wxs",
        ],
        check=True,
    )
    subprocess.run([wix("light"), "-nologo", "-spdb", "-out", output, obj], check=True)


def checksums(directory, names):
    lines = []
    for name in sorted(names):
        path = directory / name
        if not path.is_file() or not path.stat().st_size:
            raise SystemExit(f"missing or empty asset: {path}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {name}\n")
    (directory / "SHA256SUMS").write_bytes("".join(lines).encode("ascii"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=TARGETS, help="assert host OS/architecture, no cross-build")
    parser.add_argument("--native", action="store_true", help="also build DEB/RPM, PKG or x64 MSI")
    parser.add_argument(
        "--checksums",
        type=Path,
        metavar="DIR",
        help="verify the complete release asset set and write SHA256SUMS, without building",
    )
    args = parser.parse_args()
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", VERSION):
        parser.error("VERSION must be MAJOR.MINOR.PATCH")
    if args.checksums:
        expected = {name for target in TARGETS for name in asset_names(target)}
        actual = {p.name for p in args.checksums.iterdir()} - {"SHA256SUMS"}
        if actual != expected:
            parser.error(f"missing assets: {expected - actual}, unexpected assets: {actual - expected}")
        checksums(args.checksums, expected)
        return
    target = host_target()
    if args.target and args.target != target:
        parser.error(f"expected {args.target}, running on {target}")
    names = asset_names(target)
    freeze()
    portable(target, DIST / names[0])
    if args.native and target.startswith("linux-"):
        linux_packages(target, DIST / names[1], DIST / names[2])
    elif args.native and target.startswith("macos-"):
        macos_pkg(DIST / names[1])
    elif args.native and target == "windows-x64":
        windows_msi(DIST / names[1])
    outputs = names if args.native else names[:1]
    checksums(DIST, outputs)
    for name in outputs:
        print(DIST / name)


if __name__ == "__main__":
    main()

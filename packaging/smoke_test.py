#!/usr/bin/env python3
"""Exercise installed archives offline and compare native packages byte for byte."""

import argparse
import filecmp
import json
import os
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

from build_release import DIST, PROGRAMS, VERSION, asset_names, host_target


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def unpack(archive, folder, windows):
    suffix = ".exe" if windows else ""
    files = {name + suffix for name in PROGRAMS}
    files.update(["VERSION", "README.md", "README.zh-CN.md", "env.example", "install.ps1" if windows else "install.sh"])
    if windows:
        files.update(["mail-cli-gui.exe", "mail-cli.ico"])
    expected = {f"{folder.name}/{name}" for name in files}
    if windows:
        with zipfile.ZipFile(archive) as z:
            check(set(z.namelist()) == expected, f"unexpected ZIP contents: {set(z.namelist()) ^ expected}")
            z.extractall(folder.parent)
    else:
        with tarfile.open(archive) as tar:
            check(
                set(tar.getnames()) == expected and all(p.isfile() for p in tar),
                "unexpected tarball contents",
            )
            tar.extractall(folder.parent, filter="data")
    check((folder / "VERSION").read_text().strip() == VERSION, "wrong archive version")


def check_binaries(source, installed, windows):
    for name in PROGRAMS:
        name += ".exe" if windows else ""
        check(filecmp.cmp(source / name, installed / name, shallow=False), f"changed binary: {name}")
        check(os.access(installed / name, os.X_OK), f"not executable: {name}")


def check_native(target, temp, source):
    names = asset_names(target)
    if target.startswith("linux-"):
        # A correct payload alone cannot catch a new package dependency or install hook.
        deb_file, rpm_file = DIST / names[1], DIST / names[2]
        dependencies = subprocess.check_output(["dpkg-deb", "-f", deb_file, "Depends", "Pre-Depends"])
        check(not dependencies.strip(), "DEB requires external packages")
        control = temp / "control"
        subprocess.run(["dpkg-deb", "-e", deb_file, control], check=True)
        for hook in ("preinst", "postinst", "prerm", "postrm"):
            check(not (control / hook).exists(), f"unexpected DEB script: {hook}")
        requires = subprocess.check_output(["rpm", "-qpR", rpm_file]).splitlines()
        check(all(line.startswith(b"rpmlib(") for line in requires), "RPM requires external packages")
        scripts = subprocess.check_output(["rpm", "-qp", "--scripts", rpm_file])
        check(not scripts.strip(), "unexpected RPM install scripts")
        deb = temp / "deb"
        subprocess.run(["dpkg-deb", "-x", deb_file, deb], check=True)
        check_binaries(source, deb / "usr/bin", False)
        rpm = temp / "rpm"
        rpm.mkdir()
        payload = subprocess.check_output(["rpm2cpio", rpm_file])
        subprocess.run(["cpio", "-idm", "--quiet"], input=payload, cwd=rpm, check=True)
        check_binaries(source, rpm / "usr/bin", False)
    elif target == "windows-x64":
        root = temp / "msi"
        subprocess.run(["msiexec.exe", "/a", DIST / names[1], "/qn", f"TARGETDIR={root}"], check=True)
        (cli,) = root.rglob("mail-cli.exe")
        check_binaries(source, cli.parent, True)
    elif target.startswith("macos-"):
        root = temp / "pkg"
        subprocess.run(["pkgutil", "--expand-full", DIST / names[1], root], check=True)
        check(not (root / "Scripts").exists(), "unexpected PKG install scripts")
        for directory in ("Payload", "Payload/bin", "Payload/lib"):
            check((root / directory).stat().st_mode & 0o777 == 0o755, f"unexpected permissions: {directory}")
        return root / "Payload/bin"


def exercise(folder, env, windows):
    # No Python interpreter, venv, or other executables in PATH.
    env = {**env, "PATH": str(folder), "PYTHONHOME": str(folder / "missing")}
    cli = folder / ("mail-cli.exe" if windows else "mail-cli")
    server = folder / ("mail-cli-mcp.exe" if windows else "mail-cli-mcp")

    def run(*args, stdin=""):
        proc = subprocess.run(
            args,
            env=env,
            cwd=folder,
            text=True,
            input=stdin,
            check=False,
            capture_output=True,
            encoding="utf-8",
            timeout=90,
        )
        check(proc.returncode == 0, f"{args[0]} failed: {proc.stderr}")
        return proc.stdout.strip()

    check("usage:" in run(cli, "--help").lower(), "CLI help unavailable without system Python")
    check(run(cli, "--version") == f"mail-cli {VERSION}", "CLI version mismatch")
    profile = json.loads(
        run(
            cli, "--json", "account", "add", "demo", "--user", "me@example.com", "--password-env", "DEMO_PASS"
        )
    )
    check(not any(k.startswith(("imap_", "smtp_")) for k in profile), "unexpected server defaults")
    run(
        cli,
        "template",
        "add",
        "hello",
        "--subject",
        "你好，{{name}}",
        "--body-file",
        "-",
        stdin="Hello {{name}}",
    )
    preview = json.loads(
        run(
            cli,
            "--json",
            "send",
            "--to",
            "you@example.com",
            "--template",
            "hello",
            "--var",
            "name=小明",
            "--dry-run",
        )
    )
    check(preview["dry_run"] and preview["subject"] == "你好，小明", "CLI preview failed")
    calls = [
        ("initialize", {"protocolVersion": "2025-06-18"}),
        ("tools/list", {}),
        (
            "tools/call",
            {
                "name": "mail_preview",
                "arguments": {"to": "you@example.com", "template": "hello", "variables": {"name": "小明"}},
            },
        ),
    ]
    stdin = "".join(
        json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n"
        for i, (method, params) in enumerate(calls)
    )
    init, tools, message = [
        json.loads(line)["result"] for line in run(server, "--account", "demo", stdin=stdin).splitlines()
    ]
    check(init["serverInfo"]["version"] == VERSION, "MCP version mismatch")
    check("mail_send" not in {tool["name"] for tool in tools["tools"]}, "unexpected send permission")
    check(
        not message["isError"] and json.loads(message["content"][0]["text"]) == preview,
        "MCP and CLI previews differ",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true", help="also verify native installer payloads")
    args = parser.parse_args()
    target = host_target()
    windows = target.startswith("windows-")
    with tempfile.TemporaryDirectory(prefix="mail cli test ") as tmp:
        temp = Path(tmp)
        source = temp / f"mail-cli-v{VERSION}-{target}"
        installed = temp / "bin"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("MAIL_", "PYTHON", "DEMO_PASS"))}
        env.update(HOME=tmp, MAIL_CLI_BIN=str(installed), MAIL_CLI_CONFIG_DIR=str(temp / "config"))
        unpack(DIST / asset_names(target)[0], source, windows)
        install = (
            ["pwsh", "-NoProfile", "-File", source / "install.ps1", "-Bin", installed, "-NoPath", "-ShortcutDirectory", temp]
            if windows
            else ["bash", source / "install.sh"]
        )
        subprocess.run(install, cwd=temp, env=env, check=True)
        check_binaries(source, installed, windows)
        binary = installed / ("mail-cli.exe" if windows else "mail-cli")
        if windows:
            with binary.open("rb") as f:
                check(f.read(2) == b"MZ", "not a Windows executable")
                f.seek(60)
                f.seek(int.from_bytes(f.read(4), "little"))
                check(f.read(4) == b"PE\0\0", "not a Windows PE binary")
        else:
            described = subprocess.check_output(["file", str(binary)], text=True)
            check(("ELF" if target.startswith("linux") else "Mach-O") in described, "wrong native executable format")
        if windows:
            check((temp / "mail-cli.lnk").is_file(), "desktop shortcut not generated")
            check(filecmp.cmp(source / "mail-cli.ico", installed / "mail-cli.ico", shallow=False), "GUI icon mismatch")
            check(filecmp.cmp(source / "mail-cli-gui.exe", installed / "mail-cli-gui.exe", shallow=False), "GUI binary mismatch")
            command_env = {**env, "PATH": str(installed) + os.pathsep + env["PATH"]}
            for command in (["cmd.exe", "/d", "/c", "mail-cli --version"], ["pwsh", "-NoProfile", "-Command", "mail-cli --version"]):
                got = subprocess.check_output(command, cwd=temp, env=command_env, text=True, timeout=60)
                check(got.strip() == f"mail-cli {VERSION}", "CLI missing from child shell PATH")
        if args.native:
            native_bin = check_native(target, temp, source)
            if native_bin:
                exercise(native_bin, {**env, "MAIL_CLI_CONFIG_DIR": str(temp / "native config")}, windows)
        exercise(installed, env, windows)
    print(f"Verified {target} release {VERSION} offline.")


if __name__ == "__main__":
    main()

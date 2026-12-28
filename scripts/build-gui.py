"""Build the rulecanon desktop executable for the current operating system.

PyInstaller cannot cross-compile. Run this script once on each target platform
(Windows, Linux, macOS) or let the release workflow do it on native runners.
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "rulecanon-gui"
EXCLUDED_MODULES = (
    "mypy",
    "mypy_extensions",
    "ast_serialize",
    "librt",
    "setuptools",
    "pkg_resources",
    "pydantic.mypy",
    "pydantic.v1.mypy",
)
SMOKE_SOURCE = """version: 1
project:
  name: gui-smoke
targets: [agents, claude, cursor, aider, agents-yaml]
rules:
  - id: checks
    title: Checks
    body: Keep the smoke fixture local.
"""


def platform_slug() -> tuple[str, str]:
    machine = platform.machine().lower()
    arch = {
        "amd64": "x64",
        "x86_64": "x64",
        "arm64": "arm64",
        "aarch64": "arm64",
    }.get(machine, machine)
    if sys.platform.startswith("win"):
        return f"windows-{arch}", "windows"
    if sys.platform == "darwin":
        return f"macos-{arch}", "macos"
    return f"linux-{arch}", "linux"


def build_icon() -> Path | None:
    if sys.platform.startswith("win") and (ROOT / "assets/icon.ico").is_file():
        return ROOT / "assets/icon.ico"
    if sys.platform == "darwin" and (ROOT / "assets/icon.icns").is_file():
        return ROOT / "assets/icon.icns"
    return None


def clean(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)


def run(command: list[str], *, cwd: Path = ROOT) -> None:
    subprocess.run(
        command,
        cwd=cwd,
        env=os.environ | {"PYTHONUTF8": "1"},
        check=True,
        timeout=900,
    )


def archive_prefix() -> str:
    slug, _ = platform_slug()
    return f"{NAME}-{slug}"


def bundle_path(dist_dir: Path) -> Path:
    if sys.platform == "darwin":
        return dist_dir / f"{NAME}.app"
    return dist_dir / NAME


def executable_path(bundle: Path) -> Path:
    if sys.platform == "darwin":
        return bundle / "Contents/MacOS" / NAME
    if sys.platform.startswith("win"):
        return bundle / f"{NAME}.exe"
    return bundle / NAME


def package(build_dir: Path, out_dir: Path) -> list[Path]:
    slug, kind = platform_slug()
    prefix = f"{NAME}-{slug}"
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(path for path in build_dir.rglob("*") if path.is_file())
    if kind in {"windows", "linux"}:
        archive = out_dir / f"{prefix}.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as stream:
            for path in files:
                relative = path.relative_to(build_dir).as_posix()
                info = zipfile.ZipInfo(f"{prefix}/{relative}")
                if kind == "linux":
                    mode = stat.S_IMODE(path.stat().st_mode)
                    if path == executable_path(build_dir):
                        mode |= 0o755
                    info.create_system = 3
                    info.external_attr = (stat.S_IFREG | mode) << 16
                else:
                    is_executable = path.suffix.lower() in {".exe", ".dll"}
                    info.create_system = 0
                    info.external_attr = (0o100755 if is_executable else 0o100644) << 16
                stream.writestr(info, path.read_bytes())
        return [archive]
    archive = out_dir / f"{prefix}.tar.gz"
    with tarfile.open(archive, "w:gz") as stream:
        stream.add(build_dir, arcname=f"{prefix}/{build_dir.name}")
    return [archive]


def smoke_test(bundle: Path) -> None:
    slug, _ = platform_slug()
    with tempfile.TemporaryDirectory(prefix="rulecanon-gui-smoke-") as temp:
        fixture = Path(temp)
        fixture.joinpath("agents.yaml").write_text(SMOKE_SOURCE, encoding="utf-8")
        for lang in ("zh-CN", "en"):
            run_smoke(fixture, bundle, slug, lang)


def run_smoke(fixture: Path, bundle: Path, slug: str, lang: str) -> None:
    executable = executable_path(bundle)
    if not executable.is_file():
        raise SystemExit(f"Built executable is missing: {executable}")
    env = os.environ | {"PYTHONUTF8": "1"}
    xvfb: str | None = None
    if (
        slug.startswith("linux")
        and not env.get("DISPLAY")
        and not env.get("WAYLAND_DISPLAY")
    ):
        xvfb = shutil.which("xvfb-run")
        if xvfb is None:
            raise SystemExit(
                "Linux GUI smoke requires DISPLAY, WAYLAND_DISPLAY, or xvfb-run"
            )
    command = [str(executable), str(fixture), "--smoke", "--lang", lang]
    if xvfb is not None:
        command = [xvfb, "-a", *command]
    try:
        result = subprocess.run(
            command,
            cwd=fixture,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        raise SystemExit(f"GUI smoke ({lang}) timed out") from None
    if result.returncode != 0:
        raise SystemExit(
            f"GUI smoke ({lang}) failed with exit code {result.returncode}: "
            f"{result.stdout.strip()} {result.stderr.strip()}"
        )
    expected_version = tomllib.loads(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]["version"]
    if f"rulecanon-gui smoke: ok ({expected_version})" not in result.stdout:
        raise SystemExit(
            f"GUI smoke ({lang}) did not report version {expected_version}: "
            f"{result.stdout.strip()} {result.stderr.strip()}"
        )
    print(f"GUI smoke passed ({lang}, {expected_version})")


def verify_contents(bundle: Path) -> None:
    assets = [
        path
        for path in bundle.rglob("logo.png")
        if path.parent.name == "assets" and path.parent.parent.name == "rulecanon"
    ]
    if not assets:
        raise SystemExit(f"Bundled logo asset is missing under {bundle}")
    forbidden = ("mypy", "setuptools", "ast_serialize", "librt")
    for path in bundle.rglob("*"):
        relative = path.relative_to(bundle).as_posix().casefold()
        for name in forbidden:
            if (
                relative == name
                or relative.startswith(f"{name}/")
                or f"/{name}/" in relative
                or relative.endswith(f"/{name}.py")
            ):
                raise SystemExit(f"Development dependency leaked into bundle: {path}")


def verify_archive(archive: Path, *, kind: str) -> Path:
    prefix = archive_prefix()
    verify_dir = ROOT / "build/gui/verify"
    clean(verify_dir)
    verify_dir.mkdir(parents=True)
    if kind in {"windows", "linux"}:
        with zipfile.ZipFile(archive) as stream:
            infos = stream.infolist()
            if len(infos) == 0:
                raise SystemExit(f"Empty archive: {archive}")
            for info in infos:
                relative = Path(info.filename)
                if (
                    relative.is_absolute()
                    or ".." in relative.parts
                    or relative.parts[0] != prefix
                ):
                    raise SystemExit(f"Unexpected archive member: {info.filename}")
            if kind == "linux":
                target = f"{prefix}/{NAME}"
                matches = [item for item in infos if item.filename == target]
                if not matches:
                    raise SystemExit(f"Missing executable in archive: {target}")
                mode = stat.S_IMODE(matches[0].external_attr >> 16)
                if mode & 0o111 != 0o111:
                    raise SystemExit(
                        f"Linux executable lost permissions in archive: {oct(mode)}"
                    )
            stream.extractall(verify_dir)
        if kind == "linux":
            for info in infos:
                mode = stat.S_IMODE(info.external_attr >> 16)
                if mode:
                    (verify_dir / info.filename).chmod(mode)
        bundle = verify_dir / prefix
    else:
        with tarfile.open(archive) as stream:
            members = stream.getmembers()
            for member in members:
                member_path = Path(member.name)
                if (
                    member_path.is_absolute()
                    or ".." in member_path.parts
                    or member_path.parts[0] != prefix
                ):
                    raise SystemExit(f"Unexpected archive member: {member.name}")
            expected = f"{prefix}/{NAME}.app"
            if not any(
                member.name == expected and (member.isdir() or member.issym())
                for member in members
            ):
                raise SystemExit(f"Missing app bundle in archive: {expected}")
            stream.extractall(verify_dir)
        bundle = verify_dir / prefix / f"{NAME}.app"
    smoke_test(bundle)
    return bundle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "dist/gui")
    parser.add_argument(
        "--no-archive", action="store_true", help="Keep only the unpacked bundle."
    )
    args = parser.parse_args(argv)

    dist_dir = ROOT / "build/gui/dist"
    work_dir = ROOT / "build/gui/work"
    spec_dir = ROOT / "build/gui/spec"
    clean(ROOT / "build/gui")
    for directory in (dist_dir, work_dir, spec_dir):
        directory.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        NAME,
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(work_dir),
        "--specpath",
        str(spec_dir),
        "--paths",
        str(ROOT / "src"),
        "--collect-data",
        "rulecanon",
        "--copy-metadata",
        "rulecanon",
        "--hidden-import",
        "rulecanon.gui_entry",
    ]
    for module in EXCLUDED_MODULES:
        command.extend(["--exclude-module", module])
    if sys.platform == "darwin":
        command.extend(["--osx-bundle-identifier", "com.emmy470.rulecanon.gui"])
    icon = build_icon()
    if icon is not None:
        command.extend(["--icon", str(icon)])
    command.append(str(ROOT / "src/rulecanon/gui_entry.py"))
    run(command)

    bundle = bundle_path(dist_dir)
    if not bundle.exists():
        raise SystemExit(f"PyInstaller did not create {bundle}")
    verify_contents(bundle)
    smoke_test(bundle)
    print("GUI executable smoke test passed.")
    if not args.no_archive:
        archives = package(bundle, args.out_dir)
        for archive in archives:
            print(f"Built {archive} ({archive.stat().st_size} bytes)")
        _, kind = platform_slug()
        for archive in archives:
            verify_archive(archive, kind=kind)
        print("Archive extraction and smoke test passed.")
        print(f"Bundle directory: {bundle}")
    else:
        print(f"Built {bundle}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

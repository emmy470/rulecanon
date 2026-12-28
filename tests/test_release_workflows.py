from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_TARGETS = {
    "windows-x64": ("windows-latest", "rulecanon-gui-windows-x64.zip"),
    "linux-x64": ("ubuntu-latest", "rulecanon-gui-linux-x64.zip"),
    "macos-arm64": ("macos-15", "rulecanon-gui-macos-arm64.tar.gz"),
    "macos-x64": ("macos-15-intel", "rulecanon-gui-macos-x64.tar.gz"),
}


def _load_workflow(name: str) -> dict[str, object]:
    path = ROOT / ".github/workflows" / name
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _load_build_gui() -> ModuleType:
    path = ROOT / "scripts/build-gui.py"
    spec = importlib.util.spec_from_file_location("build_gui_contract", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("workflow", "job_name"),
    [("gui-release.yml", "build"), ("ci.yml", "gui")],
)
def test_gui_matrix_covers_four_native_targets(workflow: str, job_name: str) -> None:
    data = _load_workflow(workflow)
    jobs = data["jobs"]
    assert isinstance(jobs, dict)
    job = jobs[job_name]
    matrix = job["strategy"]["matrix"]
    assert set(matrix["target"]) == set(EXPECTED_TARGETS)
    actual = json.loads(job["runs-on"].split("'")[1])
    assert actual == {
        target: runner for target, (runner, _archive) in EXPECTED_TARGETS.items()
    }
    assert "[matrix.target]" in job["runs-on"]
    switch = "inputs.skip_macos" if job_name == "build" else "vars.RULECANON_SKIP_MACOS"
    assert switch in matrix["exclude"]
    exclude = json.loads(matrix["exclude"].split("&& '")[1].split("'")[0])
    omitted = {entry["target"] for entry in exclude}
    assert set(matrix["target"]) - omitted == {"windows-x64", "linux-x64"}


def test_gui_release_attests_and_verifies_all_archives() -> None:
    data = _load_workflow("gui-release.yml")
    jobs = data["jobs"]
    assert isinstance(jobs, dict)
    publish = jobs["publish"]
    assert publish["permissions"] == {
        "contents": "write",
        "id-token": "write",
        "attestations": "write",
        "artifact-metadata": "write",
    }
    steps = publish["steps"]
    by_name = {step["name"]: step for step in steps if "name" in step}
    archives = [archive for _runner, archive in EXPECTED_TARGETS.values()]
    dispatch = data[True]["workflow_dispatch"]  # PyYAML reads "on" as True.
    assert dispatch["inputs"]["skip_macos"]["default"] is False
    subject = by_name["Attest GUI release archives"]["with"]["subject-path"]
    assert subject == "gui-assets/rulecanon-gui-*"

    manifest_step = by_name["Verify archives and checksum manifest"]["run"]
    base, optional = manifest_step.split('if [[ "$SKIP_MACOS" != "true" ]]')
    assert all(archive in base for archive in archives[:2])
    assert all(archive in optional for archive in archives[2:])
    assert '"$actual_sorted" != "$expected_sorted"' in manifest_step
    assert 'sha256sum --text "${expected[@]}" > GUI-SHA256SUMS' in manifest_step
    assert "sha256sum --check GUI-SHA256SUMS" in manifest_step
    assert '"$GITHUB_REF" != "refs/tags/$RULECANON_TAG"' in manifest_step

    upload_step = by_name["Upload GUI assets to the release"]["run"]
    assert subject in upload_step
    assert "gui-assets/GUI-SHA256SUMS" in upload_step
    download = by_name["Verify published GUI assets and attestations"]["run"]
    assert "--pattern 'rulecanon-gui-*'" in download
    assert 'cmp gui-assets/GUI-SHA256SUMS "$verify_dir/GUI-SHA256SUMS"' in download

    for name in (
        "Verify GUI archive attestations",
        "Verify published GUI assets and attestations",
    ):
        step = by_name[name]
        script = step["run"]
        assert step["env"]["RULECANON_TAG"] == "${{ inputs.tag }}"
        assert '--repo "$GITHUB_REPOSITORY"' in script
        assert (
            '--signer-workflow "$GITHUB_REPOSITORY/.github/workflows/gui-release.yml"'
            in script
        )
        assert '--source-ref "refs/tags/$RULECANON_TAG"' in script
        assert "--deny-self-hosted-runners" in script


def test_ci_macos_tests_use_pinned_macos_15_intel_runner() -> None:
    data = _load_workflow("ci.yml")
    matrix = data["jobs"]["test"]["strategy"]["matrix"]
    assert matrix["os"] == ["ubuntu-latest", "windows-latest", "macos-15-intel"]
    assert "vars.RULECANON_SKIP_MACOS == 'true'" in matrix["exclude"]
    assert '[{"os":"macos-15-intel"}]' in matrix["exclude"]


@pytest.mark.parametrize(
    ("platform_name", "machine", "slug", "kind", "archive"),
    [
        ("win32", "AMD64", "windows-x64", "windows", "rulecanon-gui-windows-x64.zip"),
        ("linux", "x86_64", "linux-x64", "linux", "rulecanon-gui-linux-x64.zip"),
        (
            "darwin",
            "arm64",
            "macos-arm64",
            "macos",
            "rulecanon-gui-macos-arm64.tar.gz",
        ),
        (
            "darwin",
            "x86_64",
            "macos-x64",
            "macos",
            "rulecanon-gui-macos-x64.tar.gz",
        ),
    ],
)
def test_build_gui_archive_names_match_release_workflow(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    platform_name: str,
    machine: str,
    slug: str,
    kind: str,
    archive: str,
) -> None:
    build_gui = _load_build_gui()
    monkeypatch.setattr(build_gui.sys, "platform", platform_name)
    monkeypatch.setattr(build_gui.platform, "machine", lambda: machine)
    assert build_gui.platform_slug() == (slug, kind)

    build_dir = tmp_path / "build"
    if kind == "macos":
        executable = build_dir / "rulecanon-gui.app/Contents/MacOS/rulecanon-gui"
    elif kind == "windows":
        executable = build_dir / "rulecanon-gui.exe"
    else:
        executable = build_dir / "rulecanon-gui"
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"synthetic executable")
    archives = build_gui.package(build_dir, tmp_path / "out")
    assert [path.name for path in archives] == [archive]

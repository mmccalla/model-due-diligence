"""Run the clone helper with stub git and mdd commands, not a real repository."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("setting", "skip"), [(None, True), ("true", True), ("0", False), ("false", False), ("oops", True)]
)
def test_clone_helper_never_opts_in_to_resolution(tmp_path: Path, setting: str | None, skip: bool) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    captured = tmp_path / "captured.txt"
    fake_git = bin_dir / "git"
    fake_git.write_text('#!/bin/bash\nmkdir -p "${@: -1}"\n', encoding="utf-8")
    fake_mdd = bin_dir / "mdd"
    fake_mdd.write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "$MDD_TEST_CAPTURE"\n', encoding="utf-8")
    fake_git.chmod(0o700)
    fake_mdd.chmod(0o700)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "MDD_TEST_CAPTURE": str(captured)}
    env.pop("MDD_SKIP_EXTERNAL", None)
    if setting is not None:
        env["MDD_SKIP_EXTERNAL"] = setting
    script = Path(__file__).resolve().parents[2] / "examples" / "audit-huggingface-clone.sh"
    subprocess.run(["bash", str(script), "https://example.invalid/model", str(tmp_path / "out")], env=env, check=True)
    args = captured.read_text(encoding="utf-8").splitlines()
    assert "--allow-dependency-resolution" not in args
    assert ("--skip-external" in args) is skip

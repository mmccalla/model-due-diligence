"""Exercise user scan entry points with subprocess resolution replaced by a stub."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.helpers_external import command_result

from model_due_diligence.cli import main
from model_due_diligence.domain.models import CommandResult
from model_due_diligence.ui.app import API_V1_PREFIX, create_app
from model_due_diligence.ui.output_manager import ScanOutputManager
from model_due_diligence.ui.schemas import ScanTargetRequest


@pytest.fixture
def target(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "requirements.txt").write_text("# synthetic\n", encoding="utf-8")
    return repo


@pytest.fixture
def resolver_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def fake_resolver(**kwargs: object) -> CommandResult:
        calls.append(str(kwargs["tool"]))
        return command_result("pip-audit")

    monkeypatch.setattr("model_due_diligence.external.pip_audit.run_command", fake_resolver)
    return calls


@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        ([], 0),
        (["--allow-dependency-resolution"], 1),
        (["--allow-dependency-resolution", "--skip-pip-audit"], 0),
        (["--allow-dependency-resolution", "--skip-external"], 0),
    ],
)
def test_cli_consent_and_reports(
    target: Path, resolver_calls: list[str], flags: list[str], expected: int, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    assert (
        main(
            [
                str(target),
                "--out",
                str(out),
                "--skip-modelscan",
                "--skip-bandit",
                "--skip-semgrep",
                "--skip-detect-secrets",
                *flags,
            ]
        )
        == 0
    )
    assert len(resolver_calls) == expected
    report = json.loads((out / "model_due_diligence_report.json").read_text())
    assert len([t for t in report["tools"] if t["tool"] == "pip-audit"]) == expected
    if not expected:
        assert any(
            f["category"] in {"dependency_audit_skipped", "external_scanners_skipped"} for f in report["findings"]
        )


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({}, 0),
        ({"skip_external": False}, 0),
        ({"skip_external": False, "allow_dependency_resolution": True}, 1),
        ({"skip_external": False, "allow_dependency_resolution": True, "skip_pip_audit": True}, 0),
    ],
)
def test_dashboard_api_consent(
    target: Path, resolver_calls: list[str], options: dict[str, bool], expected: int, tmp_path: Path
) -> None:
    request = {
        "target_type": "path",
        "target": str(target),
        "options": {
            "skip_modelscan": True,
            "skip_semgrep": True,
            "skip_bandit": True,
            "skip_detect_secrets": True,
            **options,
        },
    }
    client = TestClient(create_app(output_manager=ScanOutputManager(root=tmp_path / "out")))
    response = client.post(f"{API_V1_PREFIX}/scan", json=request)
    assert response.status_code == 200
    payload = response.json()
    assert len(resolver_calls) == expected
    assert len([t for t in payload["report"]["tools"] if t["tool"] == "pip-audit"]) == expected
    if not expected:
        assert payload["warnings"]


@pytest.mark.parametrize("invalid_consent", ["true", 1, None])
def test_api_rejects_non_boolean_consent(invalid_consent: object, target: Path) -> None:
    with pytest.raises(ValueError):
        ScanTargetRequest.model_validate(
            {"target_type": "path", "target": str(target), "options": {"allow_dependency_resolution": invalid_consent}}
        )

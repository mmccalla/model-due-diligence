"""Dependency resolution requires explicit consent; all resolver calls are stubs."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from tests.helpers_external import command_result, scan_context

from model_due_diligence.domain.models import CommandResult
from model_due_diligence.external.pip_audit import PipAuditAdapter
from model_due_diligence.external.scanner_runner import ExternalScannerRunner


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    observed: list[dict[str, object]] = []

    def fake_run_command(**kwargs: object) -> CommandResult:
        observed.append(kwargs)
        return command_result("pip-audit")

    monkeypatch.setattr("model_due_diligence.external.pip_audit.run_command", fake_run_command)
    return observed


def test_default_scan_cannot_invoke_dependency_resolver(tmp_path: Path, calls: list[dict[str, object]]) -> None:
    context = replace(
        scan_context(tmp_path),
        skip_modelscan=True,
        skip_semgrep=True,
        skip_bandit=True,
        skip_detect_secrets=True,
    )
    (context.target / "requirements.txt").write_text("# synthetic\n", encoding="utf-8")
    tools, findings = ExternalScannerRunner().run_all(context)

    assert calls == []
    assert tools == []
    assert any(f.category == "dependency_audit_skipped" for f in findings)


def test_direct_adapter_default_cannot_invoke_dependency_resolver(
    tmp_path: Path, calls: list[dict[str, object]]
) -> None:
    context = scan_context(tmp_path)
    (context.target / "requirements.txt").write_text("# synthetic\n", encoding="utf-8")
    assert PipAuditAdapter().run(context) == []
    assert calls == []


@pytest.mark.parametrize(
    ("skip_external", "skip_pip_audit", "expected_calls"),
    [(False, False, 1), (False, True, 0), (True, False, 0), (True, True, 0)],
)
def test_explicit_opt_in_with_skip_precedence(
    tmp_path: Path,
    calls: list[dict[str, object]],
    skip_external: bool,
    skip_pip_audit: bool,
    expected_calls: int,
) -> None:
    context = replace(
        scan_context(tmp_path),
        allow_dependency_resolution=True,
        skip_external=skip_external,
        skip_pip_audit=skip_pip_audit,
        skip_modelscan=True,
        skip_semgrep=True,
        skip_bandit=True,
        skip_detect_secrets=True,
    )
    (context.target / "requirements.txt").write_text("# synthetic\n", encoding="utf-8")
    tools, findings = ExternalScannerRunner().run_all(context)
    assert len(calls) == len(tools) == expected_calls
    if not expected_calls:
        assert any(f.category in {"dependency_audit_skipped", "external_scanners_skipped"} for f in findings)
    calls.clear()
    PipAuditAdapter().run(context)
    assert len(calls) == expected_calls


def test_opt_in_without_supported_input_reports_no_coverage(tmp_path: Path, calls: list[dict[str, object]]) -> None:
    context = replace(
        scan_context(tmp_path),
        allow_dependency_resolution=True,
        skip_modelscan=True,
        skip_semgrep=True,
        skip_bandit=True,
        skip_detect_secrets=True,
    )
    (context.target / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    tools, findings = ExternalScannerRunner().run_all(context)
    assert calls == []
    assert tools == []
    assert any(f.category == "dependency_audit_not_applicable" for f in findings)


def test_resolver_launch_failure_is_not_a_clean_scan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    context = replace(scan_context(tmp_path), allow_dependency_resolution=True)
    (context.target / "requirements.txt").write_text("# synthetic\n", encoding="utf-8")
    monkeypatch.setattr(
        "model_due_diligence.external.pip_audit.run_command",
        lambda **_: command_result("pip-audit", exit_code=None, stderr="synthetic launch failure"),
    )
    result = PipAuditAdapter().run(context)
    assert len(result) == 1
    assert any(f.category == "external_scanner_error" for f in result[0].findings)

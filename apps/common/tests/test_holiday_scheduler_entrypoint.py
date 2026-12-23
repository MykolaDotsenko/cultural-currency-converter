"""Read-only tests of the holiday scheduled ingestion shell admission gates."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "render-holiday-sync-job.sh"


def _run(tmp_path, *, approved=None, fail=""):
    fake = tmp_path / "python"
    fake.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$*" >> "$TRACE_FILE"\n'
        'if [ "$2" = "$FAIL_STAGE" ]; then exit 11; fi\n',
        encoding="utf-8",
    )
    fake.chmod(0o755)
    trace = tmp_path / "trace.txt"
    env = {
        **os.environ,
        "PATH": f"{tmp_path}:/usr/bin:/bin",
        "TRACE_FILE": str(trace),
        "FAIL_STAGE": fail,
    }
    env.pop("HOLIDAY_SYNC_SCHEDULER_APPROVED", None)
    if approved is not None:
        env["HOLIDAY_SYNC_SCHEDULER_APPROVED"] = approved
    result = subprocess.run(
        ["bash", str(_SCRIPT)],
        cwd=_ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    calls = trace.read_text(encoding="utf-8").splitlines() if trace.exists() else []
    return result.returncode, calls


@pytest.mark.parametrize("approved", [None, "", "yes", "True", "1"])
def test_unapproved_holiday_job_has_no_side_effects(tmp_path, approved):
    code, calls = _run(tmp_path, approved=approved)
    assert code == 78
    assert calls == []


def test_approved_job_checks_the_database_first(tmp_path):
    code, calls = _run(tmp_path, approved="true")
    assert code == 0
    assert calls == [
        "manage.py audit_persistence --require-postgresql",
        "manage.py check_reference_catalog",
        "manage.py sync_public_holidays",
    ]


@pytest.mark.parametrize("fail", ["audit_persistence", "check_reference_catalog"])
def test_unhealthy_database_or_catalog_stops_the_job(tmp_path, fail):
    code, calls = _run(tmp_path, approved="true", fail=fail)
    assert code == 11
    assert not any("sync_public_holidays" in x for x in calls)

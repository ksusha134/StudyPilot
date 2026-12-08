"""Exercise the useful CI scenario and the artifact validation gate."""

import csv
import json
from pathlib import Path

import pytest

from studypilot.report import generate, verify

DEMO = Path(__file__).resolve().parents[1] / "data" / "study_week.json"


def test_demo_reports_and_validation(tmp_path):
    report = generate(DEMO, tmp_path, "example-revision")
    summary = report["summary"]
    assert summary == {
        "active_tasks": 4, "completed_tasks": 1, "capacity_minutes": 480,
        "scheduled_minutes": 420, "unscheduled_minutes": 90,
        "overdue_minutes": 60, "free_minutes": 60, "fully_planned_tasks": 2,
    }
    assert {row["task_id"]: row["minutes"] for row in report["unscheduled"]} == {
        "essay": 60, "python": 30,
    }
    verify(DEMO, tmp_path, "example-revision")
    with (tmp_path / "study-plan.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 6
    assert sum(int(row["minutes"]) for row in rows) == 420
    assert "Лабораторная по Python" in (tmp_path / "study-report.html").read_text("utf-8")
    assert "Totals verified: 420 scheduled + 90 unscheduled" in (
        tmp_path / "validation.txt"
    ).read_text("utf-8")


def test_report_reproducibility(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    for folder in (first, second):
        generate(DEMO, folder)
        verify(DEMO, folder)
    for path in first.iterdir():
        assert path.read_bytes() == (second / path.name).read_bytes()


@pytest.mark.parametrize("filename", ["study-plan.csv", "study-report.html"])
def test_modified_artifact_fails_and_removes_receipt(tmp_path, filename):
    generate(DEMO, tmp_path)
    verify(DEMO, tmp_path)
    (tmp_path / filename).write_text("corrupted", encoding="utf-8")
    with pytest.raises(ValueError, match="does not match"):
        verify(DEMO, tmp_path)
    assert not (tmp_path / "validation.txt").exists()


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [("minutes", 1000, "capacity exceeded"),
     ("day", "2026-12-11", "outside allowed dates"),
     ("task_id", "quiz", "Completed task scheduled"),
     ("minutes", 89, "Work not conserved")],
)
def test_invalid_schedule_is_rejected(tmp_path, field, value, message):
    report = generate(DEMO, tmp_path)
    report["sessions"][0][field] = value
    (tmp_path / "study-plan.json").write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        verify(DEMO, tmp_path)


def test_wrong_revision_and_summary_are_rejected(tmp_path):
    report = generate(DEMO, tmp_path)
    with pytest.raises(ValueError, match="Revision mismatch"):
        verify(DEMO, tmp_path, "wrong")
    report["summary"]["scheduled_minutes"] = 0
    (tmp_path / "study-plan.json").write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(ValueError, match="Summary totals mismatch"):
        verify(DEMO, tmp_path)


def test_empty_input(tmp_path):
    source = tmp_path / "empty.json"
    source.write_text(json.dumps({"start": "2026-12-07", "tasks": [], "availability": {}}))
    out = tmp_path / "out"
    report = generate(source, out)
    assert report["summary"]["scheduled_minutes"] == 0
    verify(source, out)


def test_html_escaping_and_csv_formula_protection(tmp_path):
    source = tmp_path / "custom.json"
    source.write_text(json.dumps({
        "start": "2026-12-07", "availability": {"2026-12-07": 30},
        "tasks": [{"id": "=1+1", "title": "<script>alert(1)</script>",
                   "deadline": "2026-12-07", "minutes": 20}],
    }), encoding="utf-8")
    out = tmp_path / "out"
    generate(source, out)
    verify(source, out)
    html = (out / "study-report.html").read_text(encoding="utf-8")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    with (out / "study-plan.csv").open(encoding="utf-8-sig", newline="") as handle:
        assert next(csv.DictReader(handle))["task_id"] == "'=1+1"

"""Generate and verify reproducible, offline study-plan artifacts."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from dataclasses import asdict
from datetime import date
from html import escape
from pathlib import Path

from studypilot.planner import Task, create_plan

CSV_FIELDS = ("day", "task_id", "task_title", "minutes")
FILES = ("study-report.html", "study-plan.json", "study-plan.csv")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def load_input(path: Path) -> tuple[date, list[Task], dict[date, int], str]:
    content = path.read_bytes()
    raw = json.loads(content)
    start = date.fromisoformat(raw["start"])
    tasks = [
        Task(**{**item, "deadline": date.fromisoformat(item["deadline"])})
        for item in raw["tasks"]
    ]
    availability = {
        date.fromisoformat(day): minutes for day, minutes in raw["availability"].items()
    }
    require(len(availability) == len(raw["availability"]), "Duplicate calendar day")
    return start, tasks, availability, hashlib.sha256(content).hexdigest()


def plain(value):
    """Convert dataclasses and dates to JSON-compatible values."""
    return json.loads(json.dumps(value, default=str, ensure_ascii=False))


def summarize(tasks, availability, sessions, unscheduled):
    used = Counter()
    for item in sessions:
        used[item["day"]] += item["minutes"]
    days = [
        {"day": day.isoformat(), "capacity": cap, "scheduled": used[day.isoformat()]}
        for day, cap in sorted(availability.items())
    ]
    scheduled = sum(item["minutes"] for item in sessions)
    pending = sum(item["minutes"] for item in unscheduled)
    total = sum(day["capacity"] for day in days)
    summary = {
        "active_tasks": sum(not task.completed for task in tasks),
        "completed_tasks": sum(task.completed for task in tasks),
        "capacity_minutes": total,
        "scheduled_minutes": scheduled,
        "unscheduled_minutes": pending,
        "overdue_minutes": sum(
            item["minutes"] for item in unscheduled if item["reason"] == "overdue"
        ),
        "free_minutes": total - scheduled,
        "fully_planned_tasks": sum(not task.completed for task in tasks)
        - len({item["task_id"] for item in unscheduled}),
    }
    return days, summary


def make_report(path: Path, revision: str = "local") -> dict:
    start, tasks, availability, digest = load_input(path)
    plan = create_plan(tasks, availability, start)
    data = plain(asdict(plan))
    days, summary = summarize(tasks, availability, data["sessions"], data["unscheduled"])
    return {
        "schema_version": 1,
        "source_sha256": digest,
        "revision": revision,
        "start": start.isoformat(),
        "tasks": plain([asdict(task) for task in sorted(tasks, key=lambda t: t.id)]),
        "days": days,
        "summary": summary,
        **data,
    }


def render_csv(report: dict) -> str:
    titles = {task["id"]: task["title"] for task in report["tasks"]}
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for item in report["sessions"]:
        # Avoid spreadsheet formula execution for user-supplied text fields.
        row = {**item, "task_title": titles[item["task_id"]]}
        for field in ("task_id", "task_title"):
            if row[field].lstrip().startswith(("=", "+", "-", "@")) or row[field].startswith(
                ("\t", "\r", "\n")
            ):
                row[field] = "'" + row[field]
        writer.writerow(row)
    return buffer.getvalue()


def render_html(report: dict) -> str:
    def e(value):
        return escape(str(value), quote=True)

    titles = {task["id"]: task["title"] for task in report["tasks"]}
    by_id = {task["id"]: task for task in report["tasks"]}
    s = report["summary"]
    days = []
    for day in report["days"]:
        cap, used = day["capacity"], day["scheduled"]
        width = round(100 * used / cap, 2) if cap else 0
        days.append(
            f'<div class="day"><span>{e(day["day"])}</span>'
            f'<div class="track"><div class="bar" style="width:{width}%"></div></div>'
            f'<strong>{used} / {cap} мин</strong></div>'
        )
    sessions = "".join(
        f'<tr><td>{e(item["day"])}</td><td>{e(titles[item["task_id"]])}</td>'
        f'<td>{item["minutes"]}</td></tr>'
        for item in sorted(report["sessions"], key=lambda x: (x["day"], x["task_id"]))
    ) or '<tr><td colspan="3">Нет запланированных занятий.</td></tr>'
    risks = []
    for item in report["unscheduled"]:
        task = by_id[item["task_id"]]
        if item["reason"] == "overdue":
            reason = "Срок прошёл. Уточните новый дедлайн."
        else:
            reason = "Не хватает времени в выбранном периоде до дедлайна."
        risks.append(
            f'<tr><td>{e(task["title"])}</td><td>{e(task["deadline"])}</td>'
            f'<td>{item["minutes"]}</td><td>{reason}</td></tr>'
        )
    risk_rows = "".join(risks) or '<tr><td colspan="4">Риски не обнаружены.</td></tr>'
    task_rows = "".join(
        f'<tr><td>{e(task["title"])}</td><td>{e(task["deadline"])}</td>'
        f'<td>{task["priority"]}</td><td>{task["minutes"]}</td>'
        f'<td>{"Выполнено" if task["completed"] else "Активно"}</td></tr>'
        for task in report["tasks"]
    ) or '<tr><td colspan="5">Нет заданий.</td></tr>'
    advice = []
    if s["overdue_minutes"]:
        advice.append("Согласуйте новые сроки просроченных заданий.")
    if s["unscheduled_minutes"] > s["overdue_minutes"]:
        advice.append("Добавьте свободное время до соответствующих дедлайнов или расширьте период.")
    if s["free_minutes"] and s["unscheduled_minutes"]:
        advice.append("Свободное время после дедлайна не компенсирует нехватку времени до него.")
    if not advice:
        advice.append("Перераспределение не требуется в рамках заданных ограничений.")
    advice_html = "".join(f"<li>{e(item)}</li>" for item in advice)
    end = report["days"][-1]["day"] if report["days"] else report["start"]
    metrics = "".join(
        f'<div class="metric"><span>{label}</span><b>{value}</b></div>'
        for label, value in [
            ("Запланировано, мин", s["scheduled_minutes"]),
            ("Не распределено, мин", s["unscheduled_minutes"]),
            ("Доступно, мин", s["capacity_minutes"]),
            ("Полностью распределено заданий", s["fully_planned_tasks"]),
        ]
    )
    return f'''<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>StudyPilot — учебный отчёт</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f3f8;color:#202034;font:15px/1.6 system-ui,sans-serif}}main{{max-width:1080px;margin:auto;padding:38px 24px 60px}}h1{{font-size:clamp(28px,5vw,46px);line-height:1.15;margin:10px 0}}h2{{font-size:20px;margin:0 0 16px}}.brand{{font-weight:750;color:#6255a5;letter-spacing:.05em}}.muted,footer{{color:#666578}}.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:25px 0}}.metric,section{{background:#fff;border:1px solid #e4e0ef;border-radius:16px;padding:20px}}.metric span{{display:block;font-size:13px;color:#666578}}.metric b{{font-size:32px}}section{{margin:16px 0}}.day{{display:grid;grid-template-columns:110px 1fr 120px;gap:12px;align-items:center;margin:14px 0}}.track{{height:13px;background:#eeeaf6;border-radius:8px;overflow:hidden}}.bar{{height:100%;background:#7564bd;border-radius:8px}}.table{{overflow:auto}}table{{border-collapse:collapse;width:100%;text-align:left}}th,td{{padding:10px;border-bottom:1px solid #e8e5ee;vertical-align:top}}th{{color:#666578;font-size:12px}}footer{{font-size:12px;overflow-wrap:anywhere}}@media(max-width:540px){{main{{padding:20px 12px}}.day{{grid-template-columns:1fr 1fr}}.track{{grid-row:2;grid-column:1/-1}}}}@media print{{body{{background:white}}section,.metric{{break-inside:avoid}}}}
</style></head><body><main><div class="brand">STUDYPILOT / ANALYTICS</div><h1>Учебный план и нагрузка</h1><p class="muted">{e(report["start"])} — {e(end)} · расчёт по заданным данным, без прогноза фактической успеваемости</p>
<div class="metrics">{metrics}</div>
<section><h2>Нагрузка по дням</h2><p class="muted">Занято / доступно. Остаток: {s["free_minutes"]} мин.</p>{"".join(days) or "Нет заданной доступности."}</section>
<section><h2>Расписание</h2><div class="table"><table><thead><tr><th>Дата</th><th>Задание</th><th>Минуты</th></tr></thead><tbody>{sessions}</tbody></table></div></section>
<section><h2>Нераспределённая работа</h2><div class="table"><table><thead><tr><th>Задание</th><th>Дедлайн</th><th>Минуты</th><th>Причина</th></tr></thead><tbody>{risk_rows}</tbody></table></div><h3>Рекомендации</h3><ul>{advice_html}</ul></section>
<section><h2>Исходные задания</h2><div class="table"><table><thead><tr><th>Задание</th><th>Дедлайн</th><th>Приоритет</th><th>Минуты</th><th>Статус</th></tr></thead><tbody>{task_rows}</tbody></table></div><p class="muted">Выполненные задания исключены из планирования. Приоритет: 3 — высокий. Алгоритм распределяет минуты, а не точное время начала занятий.</p></section>
<footer>Ревизия: {e(report["revision"])}<br>SHA-256 входных данных: {e(report["source_sha256"])}<br>Сопутствующие файлы: study-plan.json, study-plan.csv, validation.txt.</footer></main></body></html>'''


def generate(path: Path, output: Path, revision: str = "local") -> dict:
    report = make_report(path, revision)
    output.mkdir(parents=True, exist_ok=True)
    # Never leave a stale validation receipt for a newly generated report.
    (output / "validation.txt").unlink(missing_ok=True)
    (output / "study-plan.json").write_bytes(
        (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    (output / "study-plan.csv").write_bytes(render_csv(report).encode("utf-8-sig"))
    (output / "study-report.html").write_bytes(render_html(report).encode("utf-8"))
    return report


def verify(path: Path, output: Path, revision: str = "local") -> list[str]:
    """Check saved results against input, without calling the planner again."""
    receipt = output / "validation.txt"
    receipt.unlink(missing_ok=True)
    start, tasks, availability, digest = load_input(path)
    report = json.loads((output / "study-plan.json").read_text(encoding="utf-8"))
    require(report["schema_version"] == 1, "Unsupported report schema")
    require(report["source_sha256"] == digest, "Input SHA-256 mismatch")
    require(report["revision"] == revision, "Revision mismatch")
    require(report["start"] == start.isoformat(), "Start date mismatch")
    require(len({t.id for t in tasks}) == len(tasks), "Duplicate task ID in input")
    require(all(day >= start and type(cap) is int and 0 <= cap <= 1440
                for day, cap in availability.items()), "Invalid input availability")
    require(report["tasks"] == plain([asdict(t) for t in sorted(tasks, key=lambda t: t.id)]),
            "Task list differs from input")
    by_id = {task.id: task for task in tasks}
    used = Counter()
    allocated = Counter()
    pending = Counter()
    session_keys = set()
    sessions = report["sessions"]
    unscheduled = report["unscheduled"]
    for item in sessions:
        task_id, minutes = item["task_id"], item["minutes"]
        day = date.fromisoformat(item["day"])
        require(task_id in by_id, f"Unknown task: {task_id}")
        task = by_id[task_id]
        require(not task.completed, f"Completed task scheduled: {task_id}")
        require(day in availability and start <= day <= task.deadline,
                f"Session outside allowed dates: {task_id}, {day}")
        require(type(minutes) is int and minutes > 0, "Invalid session duration")
        require((day, task_id) not in session_keys, "Duplicate task/day session")
        session_keys.add((day, task_id))
        used[day] += minutes
        allocated[task_id] += minutes
    for day, minutes in used.items():
        require(minutes <= availability[day], f"Daily capacity exceeded: {day}")
    for item in unscheduled:
        task_id, minutes = item["task_id"], item["minutes"]
        require(task_id in by_id, f"Unknown unscheduled task: {task_id}")
        task = by_id[task_id]
        require(not task.completed, f"Completed task marked unscheduled: {task_id}")
        require(type(minutes) is int and minutes > 0, "Invalid unscheduled duration")
        require(task_id not in pending, f"Duplicate unscheduled entry: {task_id}")
        reason = "overdue" if task.deadline < start else "insufficient_time"
        require(item["reason"] == reason, f"Incorrect risk reason: {task_id}")
        pending[task_id] += minutes
    for task in tasks:
        expected = 0 if task.completed else task.minutes
        require(allocated[task.id] + pending[task.id] == expected,
                f"Work not conserved for task: {task.id}")
    for item in unscheduled:
        if item["reason"] == "insufficient_time":
            task = by_id[item["task_id"]]
            require(all(used[d] == cap for d, cap in availability.items() if d <= task.deadline),
                    f"Unused capacity before deadline: {task.id}")
    days, summary = summarize(tasks, availability, sessions, unscheduled)
    require(report["days"] == days, "Daily statistics mismatch")
    require(report["summary"] == summary, "Summary totals mismatch")
    require((output / "study-plan.csv").read_bytes() == render_csv(report).encode("utf-8-sig"),
            "CSV does not match verified JSON sessions")
    require((output / "study-report.html").read_bytes() == render_html(report).encode("utf-8"),
            "HTML does not match verified JSON report")
    lines = [
        f"Input SHA-256 verified: {digest}",
        f"Revision verified: {revision}",
        f"Task workload conserved: {summary['active_tasks']} active tasks",
        f"Daily capacities and deadlines verified: {len(sessions)} sessions",
        f"Unscheduled reasons verified: {len(unscheduled)} entries",
        f"Totals verified: {summary['scheduled_minutes']} scheduled + "
        f"{summary['unscheduled_minutes']} unscheduled minutes",
        "CSV and HTML match the verified JSON report",
    ]
    lines.extend(f"SHA-256 {name}: {hashlib.sha256((output / name).read_bytes()).hexdigest()}"
                 for name in FILES)
    receipt.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "verify"))
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision", default="local")
    args = parser.parse_args()
    try:
        if args.action == "generate":
            report = generate(args.input, args.output, args.revision)
            print(json.dumps(report["summary"], indent=2))
            print(f"Generated {', '.join(FILES)} in {args.output}")
        else:
            print("\n".join(verify(args.input, args.output, args.revision)))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(2, f"Report {args.action} failed: {exc}\n")


if __name__ == "__main__":
    main()

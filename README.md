# StudyPilot

StudyPilot is a student planning application. It stores university disciplines and assignments, records the time available for studying, and generates a study plan that respects deadlines, priorities, and daily capacity.

## Current functionality

- A deterministic planning algorithm that splits tasks across days and reports overdue or unscheduled work.
- A SQLite database for disciplines, tasks, and daily study availability.
- A FastAPI REST API for managing academic data and generating plans.
- Request validation for task duration, priority, task type, availability, and date ranges.
- Automated unit and API integration tests.

The browser interface provides assignment and discipline management, daily availability, a calendar with generated study sessions, and workload analytics. The project also generates a reproducible offline HTML report, JSON schedule and CSV export from a JSON dataset.

## Requirements

- Python 3.11 or newer.

## Installation

Windows Git Bash:

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements-dev.txt
```

Other platforms can activate the virtual environment with their usual Python command, for example `source .venv/bin/activate` on macOS or Linux.

## Run the API

```bash
uvicorn studypilot.api:app --reload
```

Open the StudyPilot application at `http://127.0.0.1:8000/`. Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

In the planner, choose a date range (up to 31 days), enter available minutes for each day, and generate the plan. Changes to assignments or availability invalidate the displayed plan. Analytics use estimated workload, not measured study time. The UI runs locally without a CDN or Node.js.

The default database is `studypilot.db` in the repository root. To use a different SQLAlchemy database URL, set the `STUDYPILOT_DATABASE_URL` environment variable before starting the server. Local database files are excluded from Git.

## Run the command-line planner

The original algorithm can also be run against the demonstration JSON input:

```bash
python -m studypilot data/study_week.json
```

## Tests and static analysis

```bash
python -m ruff check studypilot tests
python -m pytest -v
```

The API integration tests use a temporary SQLite database and do not modify the local application database.

## API overview

- `GET /api/health` — health check.
- `/api/disciplines` — create and list disciplines; `/api/disciplines/{id}` — read, update, and delete one discipline.
- `/api/tasks` — create and list tasks; `/api/tasks/{id}` — read, update, and delete one task.
- `PUT /api/availability/{day}` and `GET /api/availability` — manage daily study capacity.
- `GET /api/plan` — generate a plan from saved tasks and availability.

See [docs/API.md](docs/API.md) for request examples, response behavior, and status codes.

## Quality CI

The `StudyPilot - Quality CI` workflow is stored in `.gitverse/workflows/01-quality.yaml`. It runs Ruff static analysis and the planner, API, frontend and report test suite. It supports automatic runs on pushes to `master` and manual runs from GitVerse.

## Project CI

The separate `StudyPilot - Project CI` workflow (`.gitverse/workflows/02-project.yaml`) runs on changes to the report engine, planner, demo data or its workflow, and can be launched manually for an on-demand report. It needs only Python's standard library. The committed demo input (`data/study_week.json`) contains synthetic data and a fixed start date; it never reads the local SQLite database. The report uses the same planning algorithm as the app.

Generate and validate locally:

```bash
python -m studypilot.report generate data/study_week.json reports
python -m studypilot.report verify data/study_week.json reports
```

Open `reports/study-report.html` in a browser. The report contains daily capacity and allocated minutes, the schedule, unscheduled work, input tasks and rule-based recommendations. `study-plan.json` contains the data and totals; `study-plan.csv` is the schedule with UTF-8 BOM for spreadsheet import. `validation.txt` is created only after the verifier checks the source hash, revision, deadlines, capacity, conserved workload, totals and consistency of HTML/CSV with JSON. A failure exits nonzero and blocks publication. Reports include the commit hash in CI, and all four generated files are uploaded as `studypilot-study-report` on the successful run's artifact page. No generated files are committed. See [SUBMISSION.md](SUBMISSION.md) for run links once verified.

For the sample input: 480 minutes available, 420 scheduled, 90 unscheduled (60 overdue and 30 cannot fit by the deadline). This also illustrates why total free time is not sufficient if it is available after a deadline. Use another JSON file with the same format for your own offline report; keep personal data out of public CI.

## New contribution

StudyPilot was created for this assignment, replacing the instructor's demo code with a deterministic planning engine, persistent SQLite data, REST API, browser UI, report generation and validation, tests and two project-specific workflows.

## Development notes

The planner prioritizes the earliest deadline, then higher priority, then stable task ID. A deadline day is inclusive. Work that cannot fit is preserved in the result rather than silently discarded. The algorithm is deterministic and does not currently optimize the number of fully completed tasks or schedule time slots within a day.

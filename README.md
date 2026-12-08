# StudyPilot

StudyPilot is a student planning application. It stores university disciplines and assignments, records the time available for studying, and generates a study plan that respects deadlines, priorities, and daily capacity.

## Current functionality

- A deterministic planning algorithm that splits tasks across days and reports overdue or unscheduled work.
- A SQLite database for disciplines, tasks, and daily study availability.
- A FastAPI REST API for managing academic data and generating plans.
- Request validation for task duration, priority, task type, availability, and date ranges.
- Automated unit and API integration tests.

The browser interface provides assignment and discipline management, daily availability, a calendar with generated study sessions, and workload analytics. Project CI report generation is planned for the next stage.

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

The `StudyPilot - Quality CI` workflow is stored in `.gitverse/workflows/01-quality.yaml`. It runs Ruff static analysis and the planner/API test suite. It supports automatic runs on pushes to `master` and manual runs from GitVerse.

## Project CI

The project-specific automation that generates a reproducible study-plan report is not implemented yet. It will be added as a separate workflow; its generated artifact and run links will be documented here and in `SUBMISSION.md` after verification.

## Development notes

The planner prioritizes the earliest deadline, then higher priority, then stable task ID. A deadline day is inclusive. Work that cannot fit is preserved in the result rather than silently discarded. The algorithm is deterministic and does not currently optimize the number of fully completed tasks or schedule time slots within a day.

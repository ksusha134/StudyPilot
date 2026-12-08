# StudyPilot REST API

The API is served by FastAPI. Interactive documentation is available at `/docs` while the local server is running.

## Start the server

```bash
python -m pip install -r requirements-dev.txt
uvicorn studypilot.api:app --reload
```

Open `http://127.0.0.1:8000/docs` in a browser.

By default, SQLite stores data in `studypilot.db` in the repository root. Set `STUDYPILOT_DATABASE_URL` to use another SQLAlchemy database URL. The local database file is excluded from Git.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Check API availability |
| `GET`, `POST` | `/api/disciplines` | List and create disciplines |
| `GET`, `PATCH`, `DELETE` | `/api/disciplines/{id}` | Read, update, and delete a discipline |
| `GET`, `POST` | `/api/tasks` | List and create study tasks |
| `GET`, `PATCH`, `DELETE` | `/api/tasks/{id}` | Read, update, and delete a task |
| `GET` | `/api/availability?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` | Read daily study capacity |
| `PUT` | `/api/availability/{day}` | Create or replace daily study capacity |
| `GET` | `/api/plan?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` | Generate a plan from saved tasks and availability |

## Example workflow

1. Create a discipline with `POST /api/disciplines`:

```json
{
  "name": "Mathematics",
  "code": "MATH",
  "teacher": "Ivanov"
}
```

2. Create a task with `POST /api/tasks` (use the returned discipline ID):

```json
{
  "discipline_id": 1,
  "title": "Problem set 3",
  "task_type": "homework",
  "deadline": "2026-12-18",
  "estimated_minutes": 120,
  "priority": 3
}
```

3. Set daily availability with `PUT /api/availability/2026-12-16`:

```json
{
  "available_minutes": 90
}
```

4. Generate the plan with `GET /api/plan?start_date=2026-12-16&end_date=2026-12-22`.

The response contains scheduled sessions, unscheduled work with a reason (`overdue` or `insufficient_time`), and summary totals. The API delegates allocation to the tested `studypilot.planner.create_plan` function. Deleting a discipline detaches its tasks instead of deleting them, so assignment records are preserved.

## Validation and status codes

- `201 Created` — a discipline or task was created.
- `200 OK` — a resource or plan was returned or updated.
- `204 No Content` — a resource was deleted.
- `404 Not Found` — a referenced discipline or task does not exist.
- `409 Conflict` — a discipline name is already in use.
- `422 Unprocessable Content` — request data or date range is invalid.

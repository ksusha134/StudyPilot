"""FastAPI application exposing StudyPilot's academic planning features."""

import os
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from studypilot.database import (
    create_database_engine,
    create_session_factory,
    get_session,
)
from studypilot.frontend import mount_frontend
from studypilot.models import Base, DailyAvailability, Discipline, StudyTask
from studypilot.planner import Task, create_plan
from studypilot.schemas import (
    AvailabilityRead,
    AvailabilityUpsert,
    DisciplineCreate,
    DisciplineRead,
    DisciplineUpdate,
    PlanRead,
    PlanSessionRead,
    PlanSummary,
    TaskCreate,
    TaskRead,
    TaskUpdate,
    UnscheduledRead,
)

DEFAULT_DATABASE_URL = "sqlite:///./studypilot.db"
SessionDependency = Annotated[Session, Depends(get_session)]


def create_app(database_url: str | None = None) -> FastAPI:
    """Build an application instance, optionally using an isolated database."""
    resolved_url = database_url or os.getenv("STUDYPILOT_DATABASE_URL", DEFAULT_DATABASE_URL)
    engine = create_database_engine(resolved_url)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        Base.metadata.create_all(bind=engine)
        yield
        engine.dispose()

    app = FastAPI(
        title="StudyPilot API",
        description="API for managing university tasks and generating study plans.",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.state.session_factory = session_factory

    @app.get("/api/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "StudyPilot API"}

    @app.get("/api/disciplines", response_model=list[DisciplineRead], tags=["disciplines"])
    def list_disciplines(session: SessionDependency):
        return session.scalars(select(Discipline).order_by(Discipline.name)).all()

    @app.post(
        "/api/disciplines",
        response_model=DisciplineRead,
        status_code=status.HTTP_201_CREATED,
        tags=["disciplines"],
    )
    def create_discipline(payload: DisciplineCreate, session: SessionDependency):
        discipline = Discipline(**payload.model_dump())
        session.add(discipline)
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A discipline with this name already exists.",
            ) from exc
        session.refresh(discipline)
        return discipline

    @app.get(
        "/api/disciplines/{discipline_id}",
        response_model=DisciplineRead,
        tags=["disciplines"],
    )
    def get_discipline(discipline_id: int, session: SessionDependency):
        discipline = session.get(Discipline, discipline_id)
        if discipline is None:
            raise HTTPException(status_code=404, detail="Discipline not found.")
        return discipline

    @app.patch(
        "/api/disciplines/{discipline_id}",
        response_model=DisciplineRead,
        tags=["disciplines"],
    )
    def update_discipline(
        discipline_id: int, payload: DisciplineUpdate, session: SessionDependency
    ):
        discipline = session.get(Discipline, discipline_id)
        if discipline is None:
            raise HTTPException(status_code=404, detail="Discipline not found.")
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(discipline, field, value)
        try:
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A discipline with this name already exists.",
            ) from exc
        session.refresh(discipline)
        return discipline

    @app.delete(
        "/api/disciplines/{discipline_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["disciplines"],
    )
    def delete_discipline(discipline_id: int, session: SessionDependency):
        discipline = session.get(Discipline, discipline_id)
        if discipline is None:
            raise HTTPException(status_code=404, detail="Discipline not found.")
        session.delete(discipline)
        session.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.get("/api/tasks", response_model=list[TaskRead], tags=["tasks"])
    def list_tasks(
        session: SessionDependency,
        discipline_id: int | None = None,
        task_status: str | None = Query(default=None, alias="status"),
    ):
        statement = select(StudyTask).order_by(StudyTask.deadline, StudyTask.id)
        if discipline_id is not None:
            statement = statement.where(StudyTask.discipline_id == discipline_id)
        if task_status is not None:
            if task_status not in {"todo", "in_progress", "completed"}:
                raise HTTPException(status_code=422, detail="Invalid task status.")
            statement = statement.where(StudyTask.status == task_status)
        return session.scalars(statement).all()

    @app.post(
        "/api/tasks",
        response_model=TaskRead,
        status_code=status.HTTP_201_CREATED,
        tags=["tasks"],
    )
    def create_task(payload: TaskCreate, session: SessionDependency):
        if payload.discipline_id is not None and session.get(Discipline, payload.discipline_id) is None:
            raise HTTPException(status_code=404, detail="Discipline not found.")
        task = StudyTask(**payload.model_dump())
        session.add(task)
        session.commit()
        session.refresh(task)
        return task

    @app.get("/api/tasks/{task_id}", response_model=TaskRead, tags=["tasks"])
    def get_task(task_id: int, session: SessionDependency):
        task = session.get(StudyTask, task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        return task

    @app.patch("/api/tasks/{task_id}", response_model=TaskRead, tags=["tasks"])
    def update_task(task_id: int, payload: TaskUpdate, session: SessionDependency):
        task = session.get(StudyTask, task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        changes = payload.model_dump(exclude_unset=True)
        if "discipline_id" in changes and changes["discipline_id"] is not None:
            if session.get(Discipline, changes["discipline_id"]) is None:
                raise HTTPException(status_code=404, detail="Discipline not found.")
        for field, value in changes.items():
            setattr(task, field, value)
        session.commit()
        session.refresh(task)
        return task

    @app.delete("/api/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["tasks"])
    def delete_task(task_id: int, session: SessionDependency):
        task = session.get(StudyTask, task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        session.delete(task)
        session.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.put(
        "/api/availability/{day}",
        response_model=AvailabilityRead,
        tags=["availability"],
    )
    def set_availability(day: date, payload: AvailabilityUpsert, session: SessionDependency):
        availability = session.get(DailyAvailability, day)
        if availability is None:
            availability = DailyAvailability(day=day, **payload.model_dump())
            session.add(availability)
        else:
            availability.available_minutes = payload.available_minutes
        session.commit()
        session.refresh(availability)
        return availability

    @app.get(
        "/api/availability",
        response_model=list[AvailabilityRead],
        tags=["availability"],
    )
    def list_availability(
        start_date: date,
        end_date: date,
        session: SessionDependency,
    ):
        validate_date_range(start_date, end_date)
        statement = (
            select(DailyAvailability)
            .where(DailyAvailability.day.between(start_date, end_date))
            .order_by(DailyAvailability.day)
        )
        return session.scalars(statement).all()

    @app.get("/api/plan", response_model=PlanRead, tags=["planning"])
    def generate_study_plan(
        start_date: date,
        end_date: date,
        session: SessionDependency,
    ):
        validate_date_range(start_date, end_date)
        availability_rows = session.scalars(
            select(DailyAvailability)
            .where(DailyAvailability.day.between(start_date, end_date))
            .order_by(DailyAvailability.day)
        ).all()
        task_rows = session.scalars(
            select(StudyTask)
            .options(selectinload(StudyTask.discipline))
            .where(StudyTask.status != "completed")
            .order_by(StudyTask.deadline, StudyTask.id)
        ).all()

        planner_tasks = [
            Task(
                id=str(task.id),
                title=task.title,
                deadline=task.deadline,
                minutes=task.estimated_minutes,
                priority=task.priority,
                completed=task.status == "completed",
            )
            for task in task_rows
        ]
        availability = {
            row.day: row.available_minutes for row in availability_rows
        }
        plan = create_plan(planner_tasks, availability, start_date)
        task_by_id = {str(task.id): task for task in task_rows}

        sessions = [
            PlanSessionRead(
                day=item.day,
                task_id=int(item.task_id),
                task_title=task_by_id[item.task_id].title,
                discipline_name=(
                    task_by_id[item.task_id].discipline.name
                    if task_by_id[item.task_id].discipline
                    else None
                ),
                minutes=item.minutes,
            )
            for item in plan.sessions
        ]
        unscheduled = [
            UnscheduledRead(
                task_id=int(item.task_id),
                task_title=task_by_id[item.task_id].title,
                minutes=item.minutes,
                reason=item.reason,
            )
            for item in plan.unscheduled
        ]
        summary = PlanSummary(
            scheduled_minutes=sum(item.minutes for item in sessions),
            unscheduled_minutes=sum(item.minutes for item in unscheduled),
            scheduled_tasks=len({item.task_id for item in sessions}),
            unscheduled_tasks=len({item.task_id for item in unscheduled}),
        )
        return PlanRead(
            start_date=start_date,
            end_date=end_date,
            sessions=sessions,
            unscheduled=unscheduled,
            summary=summary,
        )

    mount_frontend(app)
    return app


def validate_date_range(start_date: date, end_date: date) -> None:
    """Reject inverted date ranges before querying the database."""
    if end_date < start_date:
        raise HTTPException(
            status_code=422,
            detail="end_date must be on or after start_date.",
        )


app = create_app()

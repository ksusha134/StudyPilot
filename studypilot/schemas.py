"""Pydantic request and response schemas for the StudyPilot API."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TaskType = Literal["homework", "lab", "test", "exam", "project", "reading", "other"]
TaskStatus = Literal["todo", "in_progress", "completed"]


class DisciplineCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=32)
    teacher: str | None = Field(default=None, max_length=120)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Discipline name must not be blank")
        return normalized


class DisciplineUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=32)
    teacher: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def reject_null_name(self):
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Discipline name cannot be null")
        return self

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Discipline name must not be blank")
        return normalized


class DisciplineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str | None
    teacher: str | None
    created_at: datetime


class TaskCreate(BaseModel):
    discipline_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    task_type: TaskType = "homework"
    deadline: date
    estimated_minutes: int = Field(gt=0)
    priority: int = Field(default=2, ge=1, le=3)
    status: TaskStatus = "todo"

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Task title must not be blank")
        return normalized


class TaskUpdate(BaseModel):
    discipline_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    task_type: TaskType | None = None
    deadline: date | None = None
    estimated_minutes: int | None = Field(default=None, gt=0)
    priority: int | None = Field(default=None, ge=1, le=3)
    status: TaskStatus | None = None

    @model_validator(mode="after")
    def reject_null_required_fields(self):
        required_fields = (
            "title",
            "task_type",
            "deadline",
            "estimated_minutes",
            "priority",
            "status",
        )
        for field in required_fields:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("Task title must not be blank")
        return normalized


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    discipline_id: int | None
    title: str
    description: str | None
    task_type: str
    deadline: date
    estimated_minutes: int
    priority: int
    status: str
    created_at: datetime
    updated_at: datetime


class AvailabilityUpsert(BaseModel):
    available_minutes: int = Field(ge=0, le=1440)


class AvailabilityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    day: date
    available_minutes: int


class PlanSessionRead(BaseModel):
    day: date
    task_id: int
    task_title: str
    discipline_name: str | None
    minutes: int


class UnscheduledRead(BaseModel):
    task_id: int
    task_title: str
    minutes: int
    reason: Literal["overdue", "insufficient_time"]


class PlanSummary(BaseModel):
    scheduled_minutes: int
    unscheduled_minutes: int
    scheduled_tasks: int
    unscheduled_tasks: int


class PlanRead(BaseModel):
    start_date: date
    end_date: date
    sessions: list[PlanSessionRead]
    unscheduled: list[UnscheduledRead]
    summary: PlanSummary

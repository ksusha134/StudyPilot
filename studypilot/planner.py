"""Allocate study tasks to calendar days within explicit time limits."""

from dataclasses import dataclass
from datetime import date
from typing import Literal


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    deadline: date
    minutes: int
    priority: int = 2
    completed: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("Task ID must not be empty")
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("Task title must not be empty")
        if type(self.deadline) is not date:
            raise ValueError("Deadline must be a calendar date")
        if type(self.minutes) is not int or self.minutes <= 0:
            raise ValueError("Task duration must be a positive integer")
        if type(self.priority) is not int or not 1 <= self.priority <= 3:
            raise ValueError("Priority must be between 1 and 3")
        if type(self.completed) is not bool:
            raise ValueError("Completed must be a boolean")


@dataclass(frozen=True)
class Session:
    day: date
    task_id: str
    minutes: int


@dataclass(frozen=True)
class Unscheduled:
    task_id: str
    minutes: int
    reason: Literal["overdue", "insufficient_time"]


@dataclass(frozen=True)
class Plan:
    sessions: tuple[Session, ...]
    unscheduled: tuple[Unscheduled, ...]


def create_plan(tasks: list[Task], availability: dict[date, int], start: date) -> Plan:
    """Schedule by deadline, then descending priority and ascending stable ID.

    Availability contains the exact days in the planning horizon. The deadline
    day is inclusive. Unscheduled work is retained explicitly, never discarded.
    """
    if type(start) is not date:
        raise ValueError("Start must be a calendar date")
    if len({task.id for task in tasks}) != len(tasks):
        raise ValueError("Task IDs must be unique")
    for day, minutes in availability.items():
        if type(day) is not date or day < start:
            raise ValueError("Availability must be on or after the start date")
        if type(minutes) is not int or not 0 <= minutes <= 1440:
            raise ValueError("Daily availability must be between 0 and 1440 minutes")

    remaining = dict(availability)
    days = sorted(remaining)
    sessions: list[Session] = []
    unscheduled: list[Unscheduled] = []
    for task in sorted(tasks, key=lambda t: (t.deadline, -t.priority, t.id)):
        if task.completed:
            continue
        if task.deadline < start:
            unscheduled.append(Unscheduled(task.id, task.minutes, "overdue"))
            continue
        pending = task.minutes
        for day in days:
            if day > task.deadline or pending == 0:
                break
            allocated = min(pending, remaining[day])
            if allocated:
                sessions.append(Session(day, task.id, allocated))
                remaining[day] -= allocated
                pending -= allocated
        if pending:
            unscheduled.append(Unscheduled(task.id, pending, "insufficient_time"))
    return Plan(tuple(sessions), tuple(unscheduled))

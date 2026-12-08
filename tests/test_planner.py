from datetime import date, timedelta

import pytest

from studypilot.planner import Plan, Session, Task, Unscheduled, create_plan

START = date(2026, 12, 7)
NEXT = START + timedelta(days=1)


def test_splits_task_and_includes_deadline_day():
    task = Task("a", "Lab", NEXT, 100)
    result = create_plan([task], {START: 60, NEXT: 40}, START)
    assert result == Plan((Session(START, "a", 60), Session(NEXT, "a", 40)), ())


def test_earliest_deadline_precedes_priority():
    tasks = [Task("late", "Late", NEXT, 60, 3), Task("early", "Early", START, 60, 1)]
    result = create_plan(tasks, {START: 60, NEXT: 60}, START)
    assert result.sessions == (Session(START, "early", 60), Session(NEXT, "late", 60))


def test_priority_breaks_deadline_tie():
    tasks = [Task("a", "Low", START, 40, 1), Task("b", "High", START, 40, 3)]
    result = create_plan(tasks, {START: 40}, START)
    assert result.sessions == (Session(START, "b", 40),)
    assert result.unscheduled == (Unscheduled("a", 40, "insufficient_time"),)


def test_reports_overdue_and_ignores_completed():
    previous = START - timedelta(days=1)
    tasks = [Task("old", "Old", previous, 30), Task("done", "Done", previous, 50, completed=True)]
    result = create_plan(tasks, {START: 100}, START)
    assert result == Plan((), (Unscheduled("old", 30, "overdue"),))


def test_no_work_after_deadline():
    result = create_plan([Task("a", "Lab", START, 60)], {START: 20, NEXT: 60}, START)
    assert result.sessions == (Session(START, "a", 20),)
    assert result.unscheduled == (Unscheduled("a", 40, "insufficient_time"),)


def test_empty_and_zero_availability():
    assert create_plan([], {}, START) == Plan((), ())
    task = Task("a", "Lab", START, 30)
    assert create_plan([task], {START: 0}, START).unscheduled == (
        Unscheduled("a", 30, "insufficient_time"),
    )


def test_deterministic_and_does_not_modify_input():
    tasks = [Task("b", "B", NEXT, 60), Task("a", "A", NEXT, 60)]
    limits = {NEXT: 60, START: 60}
    result = create_plan(tasks, limits, START)
    assert result == create_plan(list(reversed(tasks)), {START: 60, NEXT: 60}, START)
    assert result.sessions[0].task_id == "a"
    assert limits == {NEXT: 60, START: 60}


def test_conserves_work_and_daily_capacity():
    tasks = [Task(str(i), f"Task {i}", NEXT, 25) for i in range(6)]
    limits = {START: 50, NEXT: 40}
    result = create_plan(tasks, limits, START)
    for day, capacity in limits.items():
        assert sum(s.minutes for s in result.sessions if s.day == day) <= capacity
    for task in tasks:
        allocated = sum(s.minutes for s in result.sessions if s.task_id == task.id)
        missing = sum(s.minutes for s in result.unscheduled if s.task_id == task.id)
        assert allocated + missing == task.minutes


@pytest.mark.parametrize("minutes", [0, -1, 1.5, True])
def test_invalid_duration(minutes):
    with pytest.raises(ValueError, match="duration"):
        Task("a", "Lab", START, minutes)


@pytest.mark.parametrize("minutes", [-1, 1441, True])
def test_invalid_capacity(minutes):
    with pytest.raises(ValueError, match="availability"):
        create_plan([], {START: minutes}, START)


def test_duplicate_id_rejected():
    task = Task("a", "Lab", START, 10)
    with pytest.raises(ValueError, match="unique"):
        create_plan([task, task], {}, START)


def test_invalid_priority():
    with pytest.raises(ValueError, match="Priority"):
        Task("a", "Lab", START, 10, 4)

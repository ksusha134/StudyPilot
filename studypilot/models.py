"""SQLAlchemy models for StudyPilot's academic data."""

from datetime import date, datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for all persisted StudyPilot models."""


class Discipline(Base):
    """A university subject or course."""

    __tablename__ = "disciplines"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    teacher: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    tasks: Mapped[list["StudyTask"]] = relationship(back_populates="discipline")


class StudyTask(Base):
    """A homework item, laboratory, test, exam, or other study task."""

    __tablename__ = "study_tasks"
    __table_args__ = (
        CheckConstraint("estimated_minutes > 0", name="ck_task_positive_duration"),
        CheckConstraint("priority BETWEEN 1 AND 3", name="ck_task_priority_range"),
        CheckConstraint(
            "status IN ('todo', 'in_progress', 'completed')", name="ck_task_status"
        ),
        Index("ix_study_tasks_deadline", "deadline"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    discipline_id: Mapped[int | None] = mapped_column(
        ForeignKey("disciplines.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_type: Mapped[str] = mapped_column(String(24), default="homework", nullable=False)
    deadline: Mapped[date] = mapped_column(Date, nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="todo", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    discipline: Mapped[Discipline | None] = relationship(back_populates="tasks")


class DailyAvailability(Base):
    """The number of minutes a student can study on a calendar day."""

    __tablename__ = "daily_availability"
    __table_args__ = (
        CheckConstraint(
            "available_minutes BETWEEN 0 AND 1440", name="ck_availability_minutes_range"
        ),
    )

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    available_minutes: Mapped[int] = mapped_column(Integer, nullable=False)

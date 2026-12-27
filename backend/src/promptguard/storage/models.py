from typing import Any

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {str: Text()}


class Suite(Base):
    __tablename__ = "suites"
    __table_args__ = (
        CheckConstraint("revision > 0", name="positive_revision"),
        CheckConstraint("version = 1", name="suite_version"),
        Index("suite_history", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    slug: Mapped[str]
    revision: Mapped[int]
    version: Mapped[int]
    created_at: Mapped[str]


class Run(Base):
    __tablename__ = "runs"
    __table_args__ = (
        UniqueConstraint("suite_id", "role", name="one_run_per_role"),
        CheckConstraint("role IN ('baseline', 'candidate')", name="valid_role"),
        CheckConstraint("total_cases BETWEEN 1 AND 100", name="case_count"),
        CheckConstraint("passed_cases BETWEEN 0 AND total_cases", name="pass_count"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    suite_id: Mapped[str] = mapped_column(ForeignKey("suites.id"))
    role: Mapped[str]
    label: Mapped[str]
    passed_cases: Mapped[int]
    total_cases: Mapped[int]


evidence = JSON().with_variant(JSONB(), "postgresql")


class CaseResult(Base):
    __tablename__ = "case_results"
    __table_args__ = (
        UniqueConstraint("run_id", "position", name="one_case_per_position"),
        CheckConstraint("position >= 0", name="case_position"),
    )

    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    case_id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    score: Mapped[dict[str, Any]] = mapped_column(evidence)
    attempts: Mapped[list[dict[str, Any]]] = mapped_column(evidence)

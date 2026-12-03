"""Relational models for accounts, university records, and privacy accounting."""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class User(Base):
    """A person who can authenticate to the application."""

    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    department: Mapped[str | None] = mapped_column(String(40), nullable=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Student(Base):
    """Synthetic or institution supplied student profile data."""

    __tablename__ = "students"
    id: Mapped[int] = mapped_column(primary_key=True)
    usn: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str] = mapped_column(String(40))
    gender: Mapped[str] = mapped_column(String(20))
    age: Mapped[int] = mapped_column(Integer)
    department: Mapped[str] = mapped_column(String(40), index=True)
    semester: Mapped[int] = mapped_column(Integer)
    pincode: Mapped[str] = mapped_column(String(20))
    cgpa: Mapped[float] = mapped_column(Float)


class Mark(Base):
    """A student's score for a subject and semester."""

    __tablename__ = "marks"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    subject: Mapped[str] = mapped_column(String(120))
    semester: Mapped[int] = mapped_column(Integer)
    marks: Mapped[float] = mapped_column(Float)
    max_marks: Mapped[float] = mapped_column(Float, default=100)


class Attendance(Base):
    """Attendance percentage for one student and subject."""

    __tablename__ = "attendance"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    subject: Mapped[str] = mapped_column(String(120))
    percentage: Mapped[float] = mapped_column(Float)


class Placement(Base):
    """Placement outcome and package information for one student."""

    __tablename__ = "placements"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    company: Mapped[str] = mapped_column(String(120))
    package_lpa: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(40))


class PrivacySetting(Base):
    """Administrator-managed anonymization and query budget limits."""

    __tablename__ = "privacy_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    k_value: Mapped[int] = mapped_column(Integer, default=5)
    default_epsilon: Mapped[float] = mapped_column(Float, default=1.0)
    max_epsilon_staff: Mapped[float] = mapped_column(Float, default=2.0)
    daily_budget: Mapped[float] = mapped_column(Float, default=20.0)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class AuditLog(Base):
    """An immutable record of authentication and data access actions."""

    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80))
    details: Mapped[str] = mapped_column(String(500), default="")
    timestamp: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class PrivacyBudgetUsage(Base):
    """Per-user epsilon spend tracked independently for each date."""

    __tablename__ = "privacy_budget_usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    usage_date: Mapped[date] = mapped_column(Date, index=True)
    epsilon_used: Mapped[float] = mapped_column(Float, default=0.0)


class LmsActivity(Base):
    """Weekly learning-management-system engagement for one student."""

    __tablename__ = "lms_activity"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), unique=True, index=True)
    study_hours: Mapped[float] = mapped_column(Float)
    lms_logins: Mapped[float] = mapped_column(Float)
    assignment_pct: Mapped[float] = mapped_column(Float)


class RiskModel(Base):
    """A published differentially private dropout-risk model and its evaluation."""

    __tablename__ = "risk_models"
    id: Mapped[int] = mapped_column(primary_key=True)
    trained_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    epsilon: Mapped[float] = mapped_column(Float)
    k_value: Mapped[int] = mapped_column(Integer)
    payload: Mapped[str] = mapped_column(Text)  # JSON: weights, feature names, metrics
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

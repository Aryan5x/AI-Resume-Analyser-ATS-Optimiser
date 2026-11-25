"""
ORM models (normalized relational schema). Every user-owned table carries
user_id with an index; services always filter by the authenticated user.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (JSON, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


# --------------------------------------------------------------------------- users & auth
class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    # local accounts: bcrypt hash; Supabase accounts: "!external" (password lives in Supabase Auth)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    supabase_id: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    target_role: Mapped[str | None] = mapped_column(String(120))
    target_company: Mapped[str | None] = mapped_column(String(120))
    experience_level: Mapped[str | None] = mapped_column(String(30))
    # set by an administrator; a banned account is refused on every request (see api.deps.current_user)
    banned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ban_reason: Mapped[str | None] = mapped_column(String(300))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # updated at most every few minutes

    resumes: Mapped[list["Resume"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    subscriptions: Mapped[list["UserSubscription"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class AdminAuditLog(Base):
    """Every action taken from the admin panel: who did what to whom, and when."""
    __tablename__ = "admin_audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    admin_email: Mapped[str] = mapped_column(String(255))  # kept even if the admin account is deleted later
    action: Mapped[str] = mapped_column(String(60), index=True)
    target_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    target_email: Mapped[str | None] = mapped_column(String(255))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"
    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


# --------------------------------------------------------------------------- resumes
class Resume(TimestampMixin, Base):
    __tablename__ = "resumes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    original_filename: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(10))
    file_path: Mapped[str] = mapped_column(String(500))
    file_size: Mapped[int] = mapped_column(Integer)
    raw_text: Mapped[str] = mapped_column(Text)
    parsed: Mapped[dict] = mapped_column(JSON, default=dict)
    parse_warnings: Mapped[list] = mapped_column(JSON, default=list)
    detected_category: Mapped[str | None] = mapped_column(String(80))
    category_confidence: Mapped[float | None] = mapped_column(Float)
    user_corrected: Mapped[bool] = mapped_column(Boolean, default=False)

    user: Mapped[User] = relationship(back_populates="resumes")
    skills: Mapped[list["ExtractedSkill"]] = relationship(back_populates="resume", cascade="all, delete-orphan")
    versions: Mapped[list["ResumeVersion"]] = relationship(back_populates="resume", cascade="all, delete-orphan")
    __table_args__ = (CheckConstraint("file_type in ('pdf','docx')", name="ck_resume_file_type"),)


class ExtractedSkill(Base):
    __tablename__ = "extracted_skills"
    id: Mapped[int] = mapped_column(primary_key=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(80))
    evidence: Mapped[str] = mapped_column(String(20), default="mentioned")
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    source: Mapped[str] = mapped_column(String(20), default="parser")  # parser | user
    resume: Mapped[Resume] = relationship(back_populates="skills")
    __table_args__ = (UniqueConstraint("resume_id", "name", name="uq_resume_skill"),)


class ResumeVersion(TimestampMixin, Base):
    __tablename__ = "resume_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    target_company: Mapped[str | None] = mapped_column(String(120))
    target_role: Mapped[str | None] = mapped_column(String(120))
    content: Mapped[dict] = mapped_column(JSON, default=dict)  # structured resume document
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="optimizer")
    # use_alter: versions <-> analyses reference each other, so this FK is added after both tables exist
    analysis_id: Mapped[int | None] = mapped_column(ForeignKey("resume_analyses.id", ondelete="SET NULL", use_alter=True,
                                                              name="fk_resume_versions_analysis_id"))
    last_ats_score: Mapped[float | None] = mapped_column(Float)
    resume: Mapped[Resume] = relationship(back_populates="versions")


# --------------------------------------------------------------------------- jobs & analyses
class JobDescription(TimestampMixin, Base):
    __tablename__ = "job_descriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str | None] = mapped_column(String(200))
    company: Mapped[str | None] = mapped_column(String(120))
    text: Mapped[str] = mapped_column(Text)
    parsed: Mapped[dict] = mapped_column(JSON, default=dict)


class ResumeAnalysis(Base):
    __tablename__ = "resume_analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[int] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[int | None] = mapped_column(ForeignKey("resume_versions.id", ondelete="SET NULL"))
    job_description_id: Mapped[int] = mapped_column(ForeignKey("job_descriptions.id", ondelete="CASCADE"), index=True)
    ats_score: Mapped[float] = mapped_column(Float)
    rating: Mapped[str] = mapped_column(String(20))
    semantic_score: Mapped[float | None] = mapped_column(Float)
    fit_label: Mapped[str | None] = mapped_column(String(20))
    similarity_method: Mapped[str | None] = mapped_column(String(30))
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    model_versions: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    __table_args__ = (CheckConstraint("ats_score >= 0 AND ats_score <= 100", name="ck_ats_range"),
                      Index("ix_analysis_user_created", "user_id", "created_at"))


# --------------------------------------------------------------------------- applications
APPLICATION_STATUSES = ("saved", "applied", "assessment", "interview", "offer", "rejected")


class Application(TimestampMixin, Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    company: Mapped[str] = mapped_column(String(120))
    job_title: Mapped[str] = mapped_column(String(200))
    job_url: Mapped[str | None] = mapped_column(String(500))
    location: Mapped[str | None] = mapped_column(String(120))
    application_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="saved", index=True)
    resume_version_id: Mapped[int | None] = mapped_column(ForeignKey("resume_versions.id", ondelete="SET NULL"))
    analysis_id: Mapped[int | None] = mapped_column(ForeignKey("resume_analyses.id", ondelete="SET NULL"))
    notes_summary: Mapped[str | None] = mapped_column(Text)
    interviews: Mapped[list["Interview"]] = relationship(back_populates="application", cascade="all, delete-orphan",
                                                         order_by="Interview.scheduled_at")
    notes: Mapped[list["ApplicationNote"]] = relationship(back_populates="application", cascade="all, delete-orphan",
                                                          order_by="ApplicationNote.created_at.desc()")
    __table_args__ = (CheckConstraint("status in ('saved','applied','assessment','interview','offer','rejected')",
                                      name="ck_application_status"),)


class ApplicationStatusHistory(Base):
    """Filled by the MySQL trigger trg_application_status_audit (and by the service layer on other databases)."""
    __tablename__ = "application_status_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    old_status: Mapped[str | None] = mapped_column(String(20))
    new_status: Mapped[str] = mapped_column(String(20))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Interview(Base):
    __tablename__ = "interviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    round_name: Mapped[str] = mapped_column(String(120), default="Interview")
    mode: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(String(40))
    application: Mapped[Application] = relationship(back_populates="interviews")


class ApplicationNote(Base):
    __tablename__ = "application_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    application: Mapped[Application] = relationship(back_populates="notes")


# --------------------------------------------------------------------------- subscriptions & payments
SUBSCRIPTION_STATUSES = ("free", "pro_active", "pro_expired", "payment_pending", "cancelled")


class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)  # free | pro_monthly | pro_yearly
    name: Mapped[str] = mapped_column(String(80))
    tier: Mapped[str] = mapped_column(String(10))
    price_amount: Mapped[int] = mapped_column(Integer, default=0)  # minor units
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    interval: Mapped[str | None] = mapped_column(String(10))
    duration_days: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (CheckConstraint("tier in ('free','pro')", name="ck_plan_tier"),
                      CheckConstraint("price_amount >= 0", name="ck_plan_price"))


class UserSubscription(TimestampMixin, Base):
    __tablename__ = "user_subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("subscription_plans.id"))
    status: Mapped[str] = mapped_column(String(20), default="free")
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user: Mapped[User] = relationship(back_populates="subscriptions")
    plan: Mapped[SubscriptionPlan] = relationship()
    __table_args__ = (CheckConstraint("status in ('free','pro_active','pro_expired','payment_pending','cancelled')",
                                      name="ck_subscription_status"),)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("subscription_plans.id"))
    subscription_id: Mapped[int | None] = mapped_column(ForeignKey("user_subscriptions.id", ondelete="SET NULL"))
    provider: Mapped[str] = mapped_column(String(20))  # razorpay | dev
    provider_order_id: Mapped[str] = mapped_column(String(100), unique=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(20), default="created", index=True)
    receipt_number: Mapped[str] = mapped_column(String(40), unique=True)
    failure_reason: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    plan: Mapped[SubscriptionPlan] = relationship()
    transactions: Mapped[list["PaymentTransaction"]] = relationship(back_populates="payment", cascade="all, delete-orphan")
    __table_args__ = (CheckConstraint("status in ('created','paid','failed','refunded')", name="ck_payment_status"),
                      CheckConstraint("amount >= 0", name="ck_payment_amount"))


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(30))  # order_created | verify_success | verify_failed | webhook | refund
    provider_ref: Mapped[str | None] = mapped_column(String(120))
    amount: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30))
    details: Mapped[dict] = mapped_column(JSON, default=dict)  # sanitized: never card data
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    payment: Mapped[Payment] = relationship(back_populates="transactions")


class SubscriptionEvent(Base):
    __tablename__ = "subscription_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    subscription_id: Mapped[int | None] = mapped_column(ForeignKey("user_subscriptions.id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(60))
    provider_event_id: Mapped[str | None] = mapped_column(String(120), unique=True)  # idempotency key for webhooks
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FeatureUsage(Base):
    __tablename__ = "feature_usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    feature: Mapped[str] = mapped_column(String(60))
    period: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    count: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (UniqueConstraint("user_id", "feature", "period", name="uq_usage"),)


# --------------------------------------------------------------------------- Pro career assistant
class CareerReport(Base):
    __tablename__ = "career_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[int | None] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(40), index=True)
    target_company: Mapped[str | None] = mapped_column(String(120))
    target_role: Mapped[str | None] = mapped_column(String(120))
    input: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RoadmapItem(TimestampMixin, Base):
    __tablename__ = "roadmap_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("career_reports.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(250))
    category: Mapped[str] = mapped_column(String(40))
    priority: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(15), default="todo")
    position: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (CheckConstraint("priority in ('high','medium','optional')", name="ck_roadmap_priority"),
                      CheckConstraint("status in ('todo','in_progress','done')", name="ck_roadmap_status"))


class SavedProject(TimestampMixin, Base):
    __tablename__ = "saved_projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(15), default="saved")
    __table_args__ = (CheckConstraint("status in ('saved','in_progress','completed')", name="ck_project_status"),)

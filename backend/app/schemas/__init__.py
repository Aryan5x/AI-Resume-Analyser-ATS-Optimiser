"""Pydantic request/response schemas (validation at the API boundary)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Status = Literal["saved", "applied", "assessment", "interview", "offer", "rejected"]
Level = Literal["student", "entry", "mid", "senior"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ----------------------------------------------------------------- auth
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(default="", max_length=120)

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("Password must contain letters and numbers")
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password is too long")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    target_role: str | None = None
    target_company: str | None = None
    experience_level: str | None = None
    is_admin: bool = False
    created_at: datetime


class ProfileIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    target_role: str | None = Field(default=None, max_length=120)
    target_company: str | None = Field(default=None, max_length=120)
    experience_level: Level | None = None


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=72)
    new_password: str = Field(min_length=8, max_length=72)


# ----------------------------------------------------------------- resumes
class ResumeSummary(ORM):
    id: int
    title: str
    original_filename: str
    file_type: str
    file_size: int
    detected_category: str | None
    category_confidence: float | None
    user_corrected: bool
    created_at: datetime


class ResumeDetail(ResumeSummary):
    parsed: dict
    parse_warnings: list
    raw_text: str


class ResumeUpdateIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    headline: str | None = None
    summary: str | None = Field(default=None, max_length=4000)
    links: dict | None = None
    skills: list[Any] | None = None
    education: list[dict] | None = None
    experience: list[dict] | None = None
    projects: list[dict] | None = None
    certifications: list[str] | None = None
    achievements: list[str] | None = None
    leadership: list[str] | None = None


# ----------------------------------------------------------------- analysis
class JDIn(BaseModel):
    text: str = Field(min_length=40, max_length=30000)
    title: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default=None, max_length=120)


class AnalyzeIn(BaseModel):
    resume_id: int
    job_description: str = Field(min_length=40, max_length=30000)
    job_title: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default=None, max_length=120)
    version_id: int | None = None


class AnalysisSummary(ORM):
    id: int
    resume_id: int
    version_id: int | None
    ats_score: float
    rating: str
    semantic_score: float | None
    fit_label: str | None
    created_at: datetime


# ----------------------------------------------------------------- optimizer
class RewriteIn(BaseModel):
    bullet: str = Field(min_length=5, max_length=600)
    resume_id: int
    analysis_id: int | None = None
    job_description: str | None = Field(default=None, max_length=30000)
    target_role: str | None = Field(default=None, max_length=120)


class SaveVersionIn(BaseModel):
    resume_id: int
    name: str = Field(min_length=1, max_length=200)
    target_company: str | None = Field(default=None, max_length=120)
    target_role: str | None = Field(default=None, max_length=120)
    content: dict | None = None  # structured document; defaults to the parsed resume
    source: Literal["optimizer", "manual", "ai"] = "optimizer"
    analysis_id: int | None = None


class VersionUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    target_company: str | None = Field(default=None, max_length=120)
    target_role: str | None = Field(default=None, max_length=120)
    content: dict | None = None


class VersionOut(ORM):
    id: int
    resume_id: int
    name: str
    target_company: str | None
    target_role: str | None
    source: str
    last_ats_score: float | None
    created_at: datetime
    updated_at: datetime


class CompareIn(BaseModel):
    version_a: int
    version_b: int
    job_description: str | None = Field(default=None, max_length=30000)


# ----------------------------------------------------------------- applications
class ApplicationIn(BaseModel):
    company: str = Field(min_length=1, max_length=120)
    job_title: str = Field(min_length=1, max_length=200)
    job_url: str | None = Field(default=None, max_length=500)
    location: str | None = Field(default=None, max_length=120)
    application_date: date | None = None
    status: Status = "saved"
    resume_version_id: int | None = None
    analysis_id: int | None = None
    notes_summary: str | None = Field(default=None, max_length=4000)


class ApplicationUpdateIn(BaseModel):
    company: str | None = Field(default=None, max_length=120)
    job_title: str | None = Field(default=None, max_length=200)
    job_url: str | None = Field(default=None, max_length=500)
    location: str | None = Field(default=None, max_length=120)
    application_date: date | None = None
    status: Status | None = None
    resume_version_id: int | None = None
    notes_summary: str | None = Field(default=None, max_length=4000)


class NoteIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class InterviewIn(BaseModel):
    scheduled_at: datetime
    round_name: str = Field(default="Interview", max_length=120)
    mode: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=4000)
    outcome: str | None = Field(default=None, max_length=40)


# ----------------------------------------------------------------- payments / pro
class CreateOrderIn(BaseModel):
    plan_code: Literal["pro_monthly", "pro_yearly"]


class VerifyIn(BaseModel):
    razorpay_order_id: str = Field(max_length=100)
    razorpay_payment_id: str = Field(max_length=100)
    razorpay_signature: str = Field(max_length=200)


class FailureIn(BaseModel):
    order_id: str = Field(max_length=100)
    reason: str | None = Field(default=None, max_length=300)


class ProRequestIn(BaseModel):
    resume_id: int
    target_role: str = Field(min_length=2, max_length=120)
    target_company: str | None = Field(default=None, max_length=120)
    experience_level: Level | None = None
    job_description: str | None = Field(default=None, max_length=30000)


class RoadmapItemUpdateIn(BaseModel):
    status: Literal["todo", "in_progress", "done"]


class SaveProjectIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    data: dict


class ProjectStatusIn(BaseModel):
    status: Literal["saved", "in_progress", "completed"]

"""Request bodies of the platform and the run API (pydantic, validated before the handler runs)."""

from pydantic import BaseModel, Field


class RunCreate(BaseModel):
    upload_id: str = Field(min_length=3, max_length=80)
    use_case_id: str = Field(min_length=3, max_length=120)
    window_days: int | None = Field(default=None, ge=1, le=366)
    horizon_days: int | None = Field(default=None, ge=1, le=366)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ApprovalIn(BaseModel):
    plan_version: int = Field(ge=1)
    decision: str = Field(pattern="^approve$")
    comment: str | None = Field(default=None, max_length=500)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=500)


class EnvironmentIn(BaseModel):
    environment_id: str = Field(min_length=2, max_length=60)


class FeedbackIn(BaseModel):
    run_id: str
    rating: int = Field(ge=1, le=5)
    reason_code: str | None = Field(default=None, max_length=60)
    comment: str | None = Field(default=None, max_length=1000)


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=120, pattern=r"^[a-z0-9._-]+$")
    role: str = Field(pattern="^(admin|end_user)$")
    environment_id: str | None = None
    password: str = Field(min_length=12, max_length=500)

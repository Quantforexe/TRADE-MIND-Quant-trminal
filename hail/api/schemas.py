"""Request bodies."""

from __future__ import annotations

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=10, max_length=256)
    role: str = Field(default="member", pattern=r"^(admin|researcher|member)$")


class DocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1)
    source: str = Field(default="manual")
    sensitivity: str = Field(default="organisation", pattern=r"^(organisation|project|restricted)$")
    project_id: int | None = None
    doc_type: str = Field(default="research_note", max_length=64)
    tags: list[str] = Field(default_factory=list)
    is_protected: bool = False
    training_authorised: bool = False


class DocumentUpdate(BaseModel):
    content: str = Field(min_length=1)


class TaskSubmit(BaseModel):
    agent_id: str = Field(min_length=1, max_length=64)
    task_type: str = Field(min_length=1, max_length=64)
    payload: dict = Field(default_factory=dict)
    mode: str = Field(default="approval", pattern=r"^(approval|autonomous)$")
    background: bool = False


class ApprovalDecision(BaseModel):
    approve: bool


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_. -]+$")
    description: str = Field(default="", max_length=500)
    is_restricted: bool = False


class GrantCreate(BaseModel):
    user_id: int
    level: str = Field(default="member", pattern=r"^(member|restricted)$")


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    authorised: bool = False
    note: str = Field(default="", max_length=500)


class DatasetItem(BaseModel):
    document_version_id: int


class TrainingRights(BaseModel):
    authorised: bool


class AnalyticsSave(BaseModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_]+$")
    records: list[dict]


class AnalyticsQuery(BaseModel):
    sql: str = Field(min_length=1, max_length=2000)

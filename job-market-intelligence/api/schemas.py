from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Role(str, Enum):
    candidate = "candidate"
    recruiter = "recruiter"
    admin = "admin"


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RegisterRequest(APIModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=128)
    consent: bool
    role: Role = Role.candidate
    admin_invite_code: str | None = Field(default=None, max_length=256)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("A valid email address is required")
        return normalized


class LoginRequest(APIModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.casefold()


class TokenResponse(APIModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class CandidateProfileUpdate(APIModel):
    city: str | None = Field(default=None, max_length=120)
    region: str | None = Field(default=None, max_length=120)
    role: str | None = Field(default=None, max_length=120)
    experience_years: int | None = Field(default=None, ge=0, le=60)
    education_level: str | None = Field(default=None, max_length=80)
    languages: list[str] | None = Field(default=None, max_length=20)
    skills: list[str] | None = Field(default=None, max_length=100)
    summary: str | None = Field(default=None, max_length=5000)


class CVProfileExtractRequest(APIModel):
    cv_filename: str = Field(min_length=5, max_length=255)
    cv_base64: str = Field(min_length=16, max_length=7_000_000)


class OfferCreate(APIModel):
    title: str = Field(min_length=2, max_length=200)
    company: str = Field(min_length=2, max_length=200)
    city: str = Field(min_length=2, max_length=120)
    region: str = Field(min_length=2, max_length=120)
    sector: str = Field(default="Autre", max_length=120)
    contract_type: str = Field(default="CDI", max_length=80)
    salary_min_mad: int | None = Field(default=None, ge=0, le=10_000_000)
    salary_max_mad: int | None = Field(default=None, ge=0, le=10_000_000)
    experience_years: int | None = Field(default=None, ge=0, le=60)
    education_level: str = Field(default="Non précisé", max_length=80)
    languages: list[str] = Field(default_factory=list, max_length=20)
    skills: list[str] = Field(default_factory=list, max_length=100)
    required_skills: list[str] = Field(default_factory=list, max_length=100)
    optional_skills: list[str] = Field(default_factory=list, max_length=100)
    description: str = Field(min_length=20, max_length=10_000)

    @field_validator("salary_max_mad")
    @classmethod
    def validate_salary_range(cls, value: int | None, info):
        minimum = info.data.get("salary_min_mad")
        if value is not None and minimum is not None and value < minimum:
            raise ValueError("Maximum salary must be greater than or equal to minimum salary")
        return value


class ApplicationCreate(APIModel):
    cv_filename: str = Field(min_length=5, max_length=255)
    cv_base64: str = Field(min_length=16, max_length=7_000_000)


class AdminUserUpdate(APIModel):
    active: bool | None = None
    role: Role | None = None


class AdminUserCreate(APIModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=128)
    role: Role
    consent: bool

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("A valid email address is required")
        return normalized


class SkillCreate(APIModel):
    name: str = Field(min_length=1, max_length=120)
    aliases: list[str] = Field(default_factory=list, max_length=30)
    category: str = Field(min_length=1, max_length=80)


class SkillUpdate(APIModel):
    aliases_to_add: list[str] = Field(default_factory=list, max_length=30)
    category: str | None = Field(default=None, max_length=80)


class PaginatedResponse(APIModel):
    items: list[dict]
    total: int
    offset: int
    limit: int

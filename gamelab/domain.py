from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


class Persona(StrEnum):
    beginner = "beginner"
    casual = "casual"
    experienced = "experienced"
    competitive = "competitive"
    speedrunner = "speedrunner"
    explorer = "explorer"
    adversarial = "adversarial"
    mobile = "mobile"


class Action(BaseModel):
    kind: Literal["click", "key", "wait", "touch"]
    selector: str | None = Field(default=None, max_length=200)
    key: str | None = None
    milliseconds: int = Field(default=150, ge=0, le=2000)
    x: int = Field(default=0, ge=0, le=3840)
    y: int = Field(default=0, ge=0, le=2160)

    @model_validator(mode="after")
    def safe_action(self):
        if self.kind == "click" and not self.selector:
            raise ValueError("A click needs a selector")
        if self.kind == "key" and self.key not in {
            "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space", "Enter", "Escape",
            "w", "a", "s", "d", "p", "r", "h", "Tab",
        }:
            raise ValueError("Key not in the gameplay allowlist")
        return self


class Assertion(BaseModel):
    name: str = Field(max_length=160)
    category: Literal["stability", "performance", "playability", "user_interface", "visual_quality",
                      "accessibility", "difficulty_balance", "control_responsiveness", "progression"]
    selector: str = Field(max_length=200)
    check: Literal["visible", "text", "number_min", "number_max", "count", "attribute"]
    expected: str | float | int
    attribute: str | None = None
    severity: Literal["critical", "high", "medium", "low"] = "medium"


class CampaignSpec(BaseModel):
    game: str = Field(min_length=1, max_length=120)
    version: str = Field(min_length=1, max_length=120)
    url: str = Field(max_length=2048)
    persona: Persona = Persona.explorer
    seed: int = Field(default=914, ge=0, le=2**32-1)
    steps: int = Field(default=24, ge=0, le=300)
    repeats: int = Field(default=2, ge=2, le=5)
    width: int = Field(default=1280, ge=320, le=3840)
    height: int = Field(default=800, ge=320, le=2160)
    wait_ms: int = Field(default=250, ge=50, le=2000)
    load_timeout_ms: int = Field(default=30000, ge=1000, le=120000)
    ready_selector: str | None = Field(default=None, max_length=200)
    setup: list[Action] = Field(default_factory=list, max_length=30)
    assertions: list[Assertion] = Field(default_factory=list, max_length=60)
    allowed_keys: list[str] = Field(default_factory=lambda: ["ArrowUp", "ArrowLeft", "ArrowRight", "Space"])
    strategy: Literal["deterministic", "multimodal"] = "deterministic"
    strategic_interval: int = Field(default=12, ge=5, le=100)
    required_categories: list[str] = Field(default_factory=lambda: ["stability", "playability"])
    release_threshold: int = Field(default=85, ge=0, le=100)
    build_sha256: str | None = None
    source_commit: str | None = None
    baseline_run: str | None = None
    target_id: str | None = None

    @model_validator(mode="after")
    def validate_keys(self):
        names = [(a.name, a.category) for a in self.assertions]
        if len(names) != len(set(names)):
            raise ValueError("Assertion names must be unique within each category")
        if any(a.name in {"No uncaught JavaScript exceptions", "Game document loaded successfully"} for a in self.assertions):
            raise ValueError("Built-in stability assertion names are reserved")
        for key in self.allowed_keys:
            Action(kind="key", key=key)
        if not self.allowed_keys and self.steps:
            raise ValueError("At least one gameplay key is required")
        if self.baseline_run and not re.fullmatch(r"[a-f0-9]{24}", self.baseline_run):
            raise ValueError("Invalid baseline run identifier")
        return self


class CheckResult(BaseModel):
    name: str
    category: str
    passed: bool
    expected: Any
    actual: Any
    evidence: str
    severity: str = "medium"


class Finding(BaseModel):
    id: str
    fingerprint: str
    title: str
    status: Literal["confirmed", "observation"]
    severity: str
    priority: str
    game_version: str
    environment: dict
    evidence: list[str]
    reproduction_steps: list[str]
    expected_behavior: str
    actual_behavior: str
    reproduction_frequency: dict
    logs: list[str]
    suggested_root_cause: str
    suggested_corrective_action: str
    confidence: float
    category: str

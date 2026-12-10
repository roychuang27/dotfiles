"""Shared request and response data models for command script review."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

Decision = Literal["approve", "deny"]
RiskLevel = Literal["low", "medium", "high"]
VALID_DECISIONS: tuple[str, ...] = ("approve", "deny")
VALID_RISK_LEVELS: tuple[str, ...] = ("low", "medium", "high")


@dataclass(frozen=True)
class ReviewRequest:
    """Payload describing a script or command to display for human review."""

    script_path: str | None = None
    command: str | None = None
    cwd: str | None = None
    reason: str | None = None
    title: str = "Review Command Script"
    risk_level: RiskLevel | None = None
    timeout_seconds: int | None = None
    use_layer_shell: bool = True

    def __post_init__(self) -> None:
        has_path = isinstance(self.script_path, str) and bool(self.script_path.strip())
        has_cmd = isinstance(self.command, str) and bool(self.command.strip())
        if not has_path and not has_cmd:
            raise ValueError("Either script_path or command must be a non-empty string")
        if self.risk_level is not None and self.risk_level not in VALID_RISK_LEVELS:
            raise ValueError(
                f"risk_level must be one of {VALID_RISK_LEVELS}, got {self.risk_level!r}"
            )
        if self.timeout_seconds is not None and self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be a positive integer")

    def resolve_content(self) -> tuple[str, str]:
        """Return (display_text, sha256_hex) from script_path or inline command."""
        if self.script_path:
            path = Path(self.script_path)
            raw_bytes = path.read_bytes()
            text = raw_bytes.decode("utf-8", errors="replace")
            digest = hashlib.sha256(raw_bytes).hexdigest()
            return text, digest

        assert self.command is not None
        raw_bytes = self.command.encode("utf-8")
        return self.command, hashlib.sha256(raw_bytes).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReviewRequest:
        return cls(
            script_path=data.get("script_path"),
            command=data.get("command"),
            cwd=data.get("cwd"),
            reason=data.get("reason"),
            title=data.get("title") or "Review Command Script",
            risk_level=data.get("risk_level"),
            timeout_seconds=data.get("timeout_seconds"),
            use_layer_shell=bool(data.get("use_layer_shell", True)),
        )

    @classmethod
    def from_json(cls, raw: str) -> ReviewRequest:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("ReviewRequest JSON must be an object")
        return cls.from_dict(parsed)


@dataclass(frozen=True)
class ReviewResult:
    """Outcome returned by the review pop-up (approve or deny)."""

    decision: Decision
    approved: bool
    reason: str
    feedback: str | None = None
    script_path: str | None = None
    sha256: str | None = None

    def __post_init__(self) -> None:
        if self.decision not in VALID_DECISIONS:
            raise ValueError(
                f"decision must be one of {VALID_DECISIONS}, got {self.decision!r}"
            )
        expected_approved = self.decision == "approve"
        if self.approved != expected_approved:
            raise ValueError(
                f"approved={self.approved!r} does not match decision={self.decision!r}"
            )

    @classmethod
    def approve(
        cls,
        reason: str = "user_approved",
        feedback: str | None = None,
        script_path: str | None = None,
        sha256: str | None = None,
    ) -> ReviewResult:
        clean_fb = feedback.strip() if isinstance(feedback, str) and feedback.strip() else None
        return cls(
            decision="approve",
            approved=True,
            reason=reason,
            feedback=clean_fb,
            script_path=script_path,
            sha256=sha256,
        )

    @classmethod
    def deny(
        cls,
        reason: str = "user_denied",
        feedback: str | None = None,
        script_path: str | None = None,
        sha256: str | None = None,
    ) -> ReviewResult:
        clean_fb = feedback.strip() if isinstance(feedback, str) and feedback.strip() else None
        return cls(
            decision="deny",
            approved=False,
            reason=reason,
            feedback=clean_fb,
            script_path=script_path,
            sha256=sha256,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReviewResult:
        decision = data["decision"]
        approved = bool(data.get("approved", decision == "approve"))
        default_reason = "user_approved" if approved else "user_denied"
        reason = str(data.get("reason") or default_reason)
        raw_fb = data.get("feedback")
        feedback = raw_fb.strip() if isinstance(raw_fb, str) and raw_fb.strip() else None
        return cls(
            decision=decision,
            approved=approved,
            reason=reason,
            feedback=feedback,
            script_path=data.get("script_path"),
            sha256=data.get("sha256"),
        )

    @classmethod
    def from_json(cls, raw: str) -> ReviewResult:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("ReviewResult JSON must be an object")
        return cls.from_dict(parsed)

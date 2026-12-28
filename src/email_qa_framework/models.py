from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping


class LifecycleStage(str, Enum):
    PREFLIGHT = "preflight"
    APPROVAL = "approval"
    AUDIENCE = "audience"
    DEPLOYMENT = "deployment"
    POST_DEPLOYMENT = "post_deployment"


class CampaignState(str, Enum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    SENDING = "sending"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class QAVerdict(str, Enum):
    PASSED = "passed"
    BLOCKED = "blocked"
    REVIEW_REQUIRED = "review_required"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True)
class CampaignReference:
    provider: str
    workspace_id: str
    campaign_id: str
    name: str = ""
    kind: str = "unknown"

    def to_dict(self) -> dict[str, str]:
        return {
            "provider": self.provider,
            "workspace_id": self.workspace_id,
            "campaign_id": self.campaign_id,
            "name": self.name,
            "kind": self.kind,
        }

    @classmethod
    def from_campaign(cls, payload: Mapping[str, Any]) -> "CampaignReference":
        campaign = payload.get("campaign", {})
        metadata = payload.get("metadata", {})
        return cls(
            provider=str(metadata.get("provider", metadata.get("source", "file"))),
            workspace_id=str(metadata.get("workspace_id", "local")),
            campaign_id=str(campaign.get("id", "unknown")),
            name=str(campaign.get("name", "")),
            kind=str(campaign.get("kind", "unknown")),
        )


def derive_verdict(findings: list[Mapping[str, Any]]) -> QAVerdict:
    statuses = {str(item.get("status", "")) for item in findings}
    if "fail" in statuses:
        return QAVerdict.BLOCKED
    if "human_review" in statuses:
        return QAVerdict.REVIEW_REQUIRED
    if "warning" in statuses or "unavailable" in statuses:
        return QAVerdict.WARNING
    return QAVerdict.PASSED

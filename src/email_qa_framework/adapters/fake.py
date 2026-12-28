from __future__ import annotations

import json
from pathlib import Path

from ..models import CampaignReference


class FakeLifecycleAdapter:
    """Reads deterministic lifecycle snapshots from a synthetic scenario file."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.scenario = json.loads(self.path.read_text(encoding="utf-8"))

    def capabilities(self) -> set[str]:
        mapping = {
            "campaign": "campaign",
            "approval": "approval",
            "audience": "audience",
            "deployment": "deployment",
            "post_deployment": "metrics",
        }
        return {capability for key, capability in mapping.items() if key in self.scenario}

    def _get(self, key: str, reference: CampaignReference) -> dict:
        try:
            snapshot = self.scenario[key]
        except KeyError as exc:
            raise NotImplementedError(f"Scenario does not provide {key}") from exc
        campaign_id = str(snapshot.get("campaign_id", snapshot.get("campaign", {}).get("id", "")))
        if campaign_id and campaign_id != reference.campaign_id:
            raise ValueError(
                f"Scenario campaign {campaign_id!r} does not match run campaign {reference.campaign_id!r}"
            )
        return snapshot

    def get_campaign(self, reference: CampaignReference) -> dict:
        return self._get("campaign", reference)

    def get_approval(self, reference: CampaignReference) -> dict:
        return self._get("approval", reference)

    def get_audience(self, reference: CampaignReference) -> dict:
        return self._get("audience", reference)

    def get_deployment(self, reference: CampaignReference) -> dict:
        return self._get("deployment", reference)

    def get_metrics(self, reference: CampaignReference) -> dict:
        return self._get("post_deployment", reference)

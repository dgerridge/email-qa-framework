from __future__ import annotations

import json
from pathlib import Path

from ..models import CampaignReference


class FileAdapter:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def capabilities(self) -> set[str]:
        return {"campaign"}

    def get_campaign(self, _reference: CampaignReference | None = None) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def get_approval(self, _reference: CampaignReference) -> dict:
        raise NotImplementedError("The file adapter does not provide approval snapshots")

    def get_audience(self, _reference: CampaignReference) -> dict:
        raise NotImplementedError("The file adapter does not provide audience snapshots")

    def get_deployment(self, _reference: CampaignReference) -> dict:
        raise NotImplementedError("The file adapter does not provide deployment snapshots")

    def get_metrics(self, _reference: CampaignReference) -> dict:
        raise NotImplementedError("The file adapter does not provide metric snapshots")

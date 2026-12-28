from __future__ import annotations

import uuid

from .checks import finding
from .models import CampaignReference, CampaignState
from .registry import STAGES, run_stage_checks
from .store import RunStore, utc_now
from .validation import validate


class LifecycleService:
    def __init__(self, store: RunStore):
        self.store = store

    def start(self, campaign: dict, config: dict) -> dict:
        validate(campaign, "campaign")
        validate(config, "policy_pack")
        reference = CampaignReference.from_campaign(campaign)
        findings = run_stage_checks("preflight", campaign, config)
        state = str(campaign.get("metadata", {}).get("campaign_state", "draft"))
        if state not in {item.value for item in CampaignState}:
            raise ValueError(f"Unknown campaign state: {state}")
        policy = {
            "organization": config.get("organization", "Unknown organization"),
            "version": config.get("policy_version", "unversioned"),
        }
        run = self.store.create_run(
            f"run_{uuid.uuid4().hex}",
            reference.to_dict(),
            policy,
            campaign,
            findings,
            state,
        )
        validate(run, "qa_run")
        return run

    def observe(self, run_id: str, stage: str, adapter, config: dict) -> dict:
        validate(config, "policy_pack")
        if stage == "preflight":
            raise ValueError("Use start() to create a preflight observation")
        try:
            definition = STAGES[stage]
        except KeyError as exc:
            raise ValueError(f"Unknown lifecycle stage: {stage}") from exc
        run = self.store.get_run(run_id)
        reference = CampaignReference(**run["campaign_ref"])
        if definition.adapter_capability not in adapter.capabilities():
            source = type(adapter).__name__
            snapshot = {
                "schema_version": "0.2",
                "campaign_id": reference.campaign_id,
                "observed_at": utc_now(),
                "source": source,
                "unavailable_capability": definition.adapter_capability,
            }
            unavailable = finding(
                f"{stage}.capability_available",
                "unavailable",
                "medium",
                f"{stage.replace('_', ' ').title()} capability",
                f"The selected adapter does not provide the {definition.adapter_capability!r} capability.",
                "Use an adapter that supports this lifecycle stage.",
                stage=stage,
            )
            result = self.store.record_observation(
                run_id, stage, source, snapshot, [unavailable]
            )
            validate(result, "qa_run")
            return result
        getters = {
            "approval": adapter.get_approval,
            "audience": adapter.get_audience,
            "deployment": adapter.get_deployment,
            "post_deployment": adapter.get_metrics,
        }
        snapshot = getters[stage](reference)
        validate(snapshot, definition.schema_name)
        findings = run_stage_checks(stage, snapshot, config)
        campaign_state = snapshot.get("state") if stage == "deployment" else None
        result = self.store.record_observation(
            run_id,
            stage,
            str(snapshot.get("source", "unknown")),
            snapshot,
            findings,
            campaign_state,
        )
        validate(result, "qa_run")
        return result

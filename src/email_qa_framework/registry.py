from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .checks import CHECKS
from .lifecycle_checks import (
    check_audience_volume,
    check_deployment_state,
    check_deployment_volume,
    check_human_approval,
    check_required_suppressions,
    record_metric_snapshot,
)


Check = Callable[[dict, dict], dict]


@dataclass(frozen=True)
class StageDefinition:
    schema_name: str
    adapter_capability: str
    checks: tuple[Check, ...]


STAGES = {
    "preflight": StageDefinition("campaign", "campaign", tuple(CHECKS)),
    "approval": StageDefinition(
        "approval_snapshot",
        "approval",
        (check_human_approval,),
    ),
    "audience": StageDefinition(
        "audience_snapshot",
        "audience",
        (check_audience_volume, check_required_suppressions),
    ),
    "deployment": StageDefinition(
        "deployment_snapshot",
        "deployment",
        (check_deployment_state, check_deployment_volume),
    ),
    "post_deployment": StageDefinition(
        "metric_snapshot",
        "metrics",
        (record_metric_snapshot,),
    ),
}


def run_stage_checks(stage: str, snapshot: dict, config: dict) -> list[dict]:
    try:
        definition = STAGES[stage]
    except KeyError as exc:
        raise ValueError(f"Unknown lifecycle stage: {stage}") from exc
    subject = snapshot.get("message", {}) if stage == "preflight" else snapshot
    return [check(subject, config) for check in definition.checks]

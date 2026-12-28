from __future__ import annotations

from .checks import finding


def check_human_approval(snapshot, _config):
    decision = snapshot.get("decision")
    reviewer_role = str(snapshot.get("reviewer_role", "designated reviewer"))
    if decision == "approved":
        return finding(
            "approval.final_review",
            "pass",
            "low",
            "Final content approval",
            f"Final approval was recorded by {reviewer_role}.",
            stage="approval",
            evidence=[snapshot.get("note")] if snapshot.get("note") else None,
        )
    return finding(
        "approval.final_review",
        "fail",
        "high",
        "Final content approval",
        f"Final approval was rejected by {reviewer_role}.",
        "Resolve the review feedback before deployment.",
        [snapshot.get("note")] if snapshot.get("note") else None,
        stage="approval",
    )


def check_audience_volume(snapshot, config):
    policy = config.get("audience", {})
    count = int(snapshot.get("sendable_count", 0))
    expected_min = policy.get("expected_min")
    expected_max = policy.get("expected_max")
    metrics = {
        "actual": count,
        "expected_min": expected_min,
        "expected_max": expected_max,
    }
    if expected_min is None and expected_max is None:
        return finding(
            "audience.expected_volume",
            "not_applicable",
            "info",
            "Expected audience volume",
            "No expected audience range is configured.",
            stage="audience",
            metrics=metrics,
        )
    below = expected_min is not None and count < int(expected_min)
    above = expected_max is not None and count > int(expected_max)
    if below or above:
        return finding(
            "audience.expected_volume",
            "fail",
            "high",
            "Expected audience volume",
            f"The sendable audience is {count:,}, outside the configured range.",
            "Confirm the target definition and suppressions before launch.",
            stage="audience",
            metrics=metrics,
        )
    return finding(
        "audience.expected_volume",
        "pass",
        "low",
        "Expected audience volume",
        f"The sendable audience of {count:,} is within the configured range.",
        stage="audience",
        metrics=metrics,
    )


def check_required_suppressions(snapshot, config):
    required = set(config.get("audience", {}).get("required_suppressions", []))
    present = {str(item.get("id")) for item in snapshot.get("suppressions", [])}
    missing = sorted(required - present)
    if missing:
        return finding(
            "audience.required_suppressions",
            "fail",
            "critical",
            "Required suppressions",
            f"{len(missing)} required suppression(s) are missing.",
            "Attach every required suppression before launch.",
            missing,
            stage="audience",
        )
    if not required:
        return finding(
            "audience.required_suppressions",
            "not_applicable",
            "info",
            "Required suppressions",
            "No required suppressions are configured.",
            stage="audience",
        )
    return finding(
        "audience.required_suppressions",
        "pass",
        "low",
        "Required suppressions",
        "Every configured suppression is present.",
        stage="audience",
        evidence=sorted(required),
    )


def check_deployment_volume(snapshot, config):
    expected = snapshot.get("expected_count")
    actual = snapshot.get("sent_count")
    if expected is None or actual is None:
        return finding(
            "deployment.send_volume",
            "unavailable",
            "medium",
            "Deployment volume",
            "Expected and sent counts are both required to evaluate deployment volume.",
            stage="deployment",
        )
    expected = int(expected)
    actual = int(actual)
    state = snapshot.get("state", "unknown")
    if state != "completed" and actual <= expected:
        return finding(
            "deployment.send_volume",
            "not_applicable",
            "info",
            "Deployment volume",
            f"Final volume variance is not evaluated while the campaign state is {state}.",
            stage="deployment",
            metrics={"expected": expected, "actual": actual},
        )
    difference = actual - expected
    percent = abs(difference) / expected * 100 if expected else (0.0 if actual == 0 else 100.0)
    policy = config.get("deployment", {})
    warning = float(policy.get("volume_warning_percent", 10))
    critical = float(policy.get("volume_critical_percent", 20))
    minimum = int(policy.get("minimum_variance", 0))
    metrics = {
        "expected": expected,
        "actual": actual,
        "difference": difference,
        "variance_percent": round(percent, 4),
    }
    if abs(difference) >= minimum and percent >= critical:
        return finding(
            "deployment.send_volume",
            "fail",
            "critical",
            "Deployment volume",
            f"Sent volume differs from expected volume by {percent:.1f}% ({difference:+,}).",
            "Investigate targeting and deployment status immediately.",
            stage="deployment",
            metrics=metrics,
        )
    if abs(difference) >= minimum and percent >= warning:
        return finding(
            "deployment.send_volume",
            "warning",
            "high",
            "Deployment volume",
            f"Sent volume differs from expected volume by {percent:.1f}% ({difference:+,}).",
            "Confirm whether this variance is expected.",
            stage="deployment",
            metrics=metrics,
        )
    return finding(
        "deployment.send_volume",
        "pass",
        "low",
        "Deployment volume",
        f"Sent volume is within the configured variance threshold ({difference:+,}).",
        stage="deployment",
        metrics=metrics,
    )


def check_deployment_state(snapshot, _config):
    state = snapshot.get("state", "unknown")
    if state == "unknown":
        return finding(
            "deployment.confirmation",
            "unavailable",
            "medium",
            "Deployment confirmation",
            "The provider did not return a recognized campaign state.",
            stage="deployment",
        )
    return finding(
        "deployment.confirmation",
        "pass",
        "low",
        "Deployment confirmation",
        f"The provider reports the campaign state as {state}.",
        stage="deployment",
    )


def record_metric_snapshot(snapshot, _config):
    metrics = snapshot.get("metrics", {})
    if not metrics:
        return finding(
            "post_deployment.metrics_available",
            "unavailable",
            "medium",
            "Post-deployment metrics",
            "No campaign metrics were returned.",
            stage="post_deployment",
        )
    return finding(
        "post_deployment.metrics_available",
        "pass",
        "info",
        "Post-deployment metrics",
        f"Recorded {len(metrics)} normalized campaign metric(s).",
        stage="post_deployment",
        metrics=metrics,
    )

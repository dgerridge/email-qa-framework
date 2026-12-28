from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from .models import QAVerdict, derive_verdict


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class RunStore(Protocol):
    def create_run(
        self,
        run_id: str,
        campaign_ref: dict,
        policy: dict,
        snapshot: dict,
        findings: list[dict],
        campaign_state: str = "draft",
    ) -> dict: ...

    def record_observation(
        self,
        run_id: str,
        stage: str,
        source: str,
        snapshot: dict,
        findings: list[dict],
        campaign_state: str | None = None,
    ) -> dict: ...

    def get_run(self, run_id: str) -> dict: ...


class SQLiteRunStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    schema_version TEXT NOT NULL,
                    campaign_ref_json TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    campaign_state TEXT NOT NULL,
                    qa_verdict TEXT NOT NULL,
                    policy_json TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS observations (
                    observation_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(run_id),
                    stage TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    source TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    UNIQUE(run_id, fingerprint)
                );
                CREATE TABLE IF NOT EXISTS findings (
                    finding_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(run_id),
                    observation_id TEXT NOT NULL REFERENCES observations(observation_id),
                    data_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS transitions (
                    transition_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(run_id),
                    changed_at TEXT NOT NULL,
                    from_stage TEXT,
                    to_stage TEXT NOT NULL,
                    from_campaign_state TEXT,
                    to_campaign_state TEXT NOT NULL,
                    from_qa_verdict TEXT,
                    to_qa_verdict TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS observations_run_idx ON observations(run_id, observed_at);
                CREATE INDEX IF NOT EXISTS findings_run_idx ON findings(run_id);
                CREATE INDEX IF NOT EXISTS transitions_run_idx ON transitions(run_id, changed_at);
                """
            )

    def create_run(
        self,
        run_id: str,
        campaign_ref: dict,
        policy: dict,
        snapshot: dict,
        findings: list[dict],
        campaign_state: str = "draft",
    ) -> dict:
        now = utc_now()
        initial_verdict = derive_verdict(findings).value
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO runs (
                    run_id, schema_version, campaign_ref_json, stage, campaign_state,
                    qa_verdict, policy_json, started_at, updated_at
                ) VALUES (?, '0.2', ?, 'preflight', ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    _json(campaign_ref),
                    campaign_state,
                    initial_verdict,
                    _json(policy),
                    now,
                    now,
                ),
            )
        result = self.record_observation(
            run_id,
            "preflight",
            str(snapshot.get("metadata", {}).get("source", "file")),
            snapshot,
            findings,
            campaign_state,
        )
        with self._connect() as connection:
            first = connection.execute(
                "SELECT 1 FROM transitions WHERE run_id = ? LIMIT 1", (run_id,)
            ).fetchone()
            if not first:
                connection.execute(
                    """
                    INSERT INTO transitions VALUES (?, ?, ?, NULL, 'preflight', NULL, ?, NULL, ?)
                    """,
                    (
                        f"transition_{uuid.uuid4().hex}",
                        run_id,
                        now,
                        campaign_state,
                        result["qa_verdict"],
                    ),
                )
        return self.get_run(run_id)

    def _current_findings(self, connection: sqlite3.Connection, run_id: str) -> list[dict]:
        rows = connection.execute(
            """
            SELECT o.stage, o.observation_id, o.observed_at, f.data_json
            FROM observations o
            JOIN findings f ON f.observation_id = o.observation_id
            WHERE o.run_id = ?
            ORDER BY o.observed_at, o.rowid
            """,
            (run_id,),
        ).fetchall()
        latest_by_stage: dict[str, str] = {}
        for row in rows:
            latest_by_stage[row["stage"]] = row["observation_id"]
        current = [
            json.loads(row["data_json"])
            for row in rows
            if latest_by_stage[row["stage"]] == row["observation_id"]
        ]
        resolved_rule_ids = {
            item["rule_id"]
            for item in current
            if item.get("stage") == "approval" and item.get("status") in {"pass", "fail"}
        }
        return [
            item
            for item in current
            if not (
                item.get("stage") != "approval"
                and item.get("rule_id") in resolved_rule_ids
            )
        ]

    def record_observation(
        self,
        run_id: str,
        stage: str,
        source: str,
        snapshot: dict,
        findings: list[dict],
        campaign_state: str | None = None,
    ) -> dict:
        observed_at = str(snapshot.get("observed_at", utc_now()))
        fingerprint = hashlib.sha256(
            _json({"stage": stage, "source": source, "data": snapshot}).encode()
        ).hexdigest()
        with self._connect() as connection:
            run = connection.execute(
                "SELECT * FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if run is None:
                raise KeyError(f"Unknown run: {run_id}")
            duplicate = connection.execute(
                "SELECT observation_id FROM observations WHERE run_id = ? AND fingerprint = ?",
                (run_id, fingerprint),
            ).fetchone()
            if duplicate:
                return self.get_run(run_id)

            observation_id = f"observation_{uuid.uuid4().hex}"
            connection.execute(
                "INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?, ?)",
                (observation_id, run_id, stage, observed_at, source, fingerprint, _json(snapshot)),
            )
            for item in findings:
                finding_id = str(item.get("finding_id", f"finding_{uuid.uuid4().hex}"))
                enriched = {
                    **item,
                    "finding_id": finding_id,
                    "stage": item.get("stage", stage),
                    "observed_at": item.get("observed_at", observed_at),
                    "source": item.get("source", source),
                }
                connection.execute(
                    "INSERT INTO findings VALUES (?, ?, ?, ?)",
                    (finding_id, run_id, observation_id, _json(enriched)),
                )

            current_findings = self._current_findings(connection, run_id)
            verdict = (
                derive_verdict(current_findings).value
                if current_findings
                else QAVerdict.PASSED.value
            )
            next_state = campaign_state or run["campaign_state"]
            now = utc_now()
            completed_at = now if next_state in {"completed", "cancelled"} else run["completed_at"]
            changed = (
                run["stage"] != stage
                or run["campaign_state"] != next_state
                or run["qa_verdict"] != verdict
            )
            connection.execute(
                """
                UPDATE runs
                SET stage = ?, campaign_state = ?, qa_verdict = ?, updated_at = ?, completed_at = ?
                WHERE run_id = ?
                """,
                (stage, next_state, verdict, now, completed_at, run_id),
            )
            if changed:
                connection.execute(
                    "INSERT INTO transitions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        f"transition_{uuid.uuid4().hex}",
                        run_id,
                        now,
                        run["stage"],
                        stage,
                        run["campaign_state"],
                        next_state,
                        run["qa_verdict"],
                        verdict,
                    ),
                )
        return self.get_run(run_id)

    def get_run(self, run_id: str) -> dict:
        with self._connect() as connection:
            run = connection.execute(
                "SELECT * FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if run is None:
                raise KeyError(f"Unknown run: {run_id}")
            observations = [
                {
                    "observation_id": row["observation_id"],
                    "stage": row["stage"],
                    "observed_at": row["observed_at"],
                    "source": row["source"],
                    "data": json.loads(row["data_json"]),
                }
                for row in connection.execute(
                    "SELECT * FROM observations WHERE run_id = ? ORDER BY observed_at, rowid",
                    (run_id,),
                )
            ]
            findings = [
                json.loads(row["data_json"])
                for row in connection.execute(
                    "SELECT data_json FROM findings WHERE run_id = ? ORDER BY rowid", (run_id,)
                )
            ]
            transitions = [
                {
                    "transition_id": row["transition_id"],
                    "changed_at": row["changed_at"],
                    "from_stage": row["from_stage"],
                    "to_stage": row["to_stage"],
                    "from_campaign_state": row["from_campaign_state"],
                    "to_campaign_state": row["to_campaign_state"],
                    "from_qa_verdict": row["from_qa_verdict"],
                    "to_qa_verdict": row["to_qa_verdict"],
                }
                for row in connection.execute(
                    "SELECT * FROM transitions WHERE run_id = ? ORDER BY changed_at, rowid",
                    (run_id,),
                )
            ]
            return {
                "schema_version": run["schema_version"],
                "run_id": run["run_id"],
                "campaign_ref": json.loads(run["campaign_ref_json"]),
                "stage": run["stage"],
                "campaign_state": run["campaign_state"],
                "qa_verdict": run["qa_verdict"],
                "policy": json.loads(run["policy_json"]),
                "started_at": run["started_at"],
                "updated_at": run["updated_at"],
                "completed_at": run["completed_at"],
                "observations": observations,
                "findings": findings,
                "transitions": transitions,
            }

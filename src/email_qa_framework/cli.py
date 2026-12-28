from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .adapters import FakeLifecycleAdapter
from .lifecycle import LifecycleService
from .report import write_lifecycle_report, write_report
from .runner import run_qa
from .store import SQLiteRunStore


COMMANDS = {"preflight", "observe", "show", "report"}
DEFAULT_DB = Path(".email-qa/runs.sqlite3")


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _legacy(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description="Run email QA against a canonical campaign JSON file.")
    parser.add_argument("campaign", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = run_qa(_load(args.campaign), _load(args.config))
    output = write_report(report, args.output)
    print(f"{report['verdict']}: {output}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run lifecycle-aware email QA.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    preflight = subparsers.add_parser("preflight", help="Create a durable run from a campaign file")
    preflight.add_argument("campaign", type=Path)
    preflight.add_argument("--config", type=Path, required=True)
    preflight.add_argument("--db", type=Path, default=DEFAULT_DB)
    preflight.add_argument("--output", type=Path)

    observe = subparsers.add_parser("observe", help="Append a synthetic lifecycle observation")
    observe.add_argument("run_id")
    observe.add_argument(
        "--stage",
        choices=["approval", "audience", "deployment", "post_deployment"],
        required=True,
    )
    observe.add_argument("--scenario", type=Path, required=True)
    observe.add_argument("--config", type=Path, required=True)
    observe.add_argument("--db", type=Path, default=DEFAULT_DB)
    observe.add_argument("--output", type=Path)

    show = subparsers.add_parser("show", help="Print a stored lifecycle run as JSON")
    show.add_argument("run_id")
    show.add_argument("--db", type=Path, default=DEFAULT_DB)

    report = subparsers.add_parser("report", help="Render an HTML lifecycle report")
    report.add_argument("run_id")
    report.add_argument("--db", type=Path, default=DEFAULT_DB)
    report.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in COMMANDS | {"-h", "--help"}:
        return _legacy(argv)

    args = _parser().parse_args(argv)
    store = SQLiteRunStore(args.db)
    service = LifecycleService(store)
    if args.command == "preflight":
        run = service.start(_load(args.campaign), _load(args.config))
        if args.output:
            write_lifecycle_report(run, args.output)
        print(f"{run['run_id']}: {run['qa_verdict']}")
    elif args.command == "observe":
        run = service.observe(
            args.run_id,
            args.stage,
            FakeLifecycleAdapter(args.scenario),
            _load(args.config),
        )
        if args.output:
            write_lifecycle_report(run, args.output)
        print(f"{run['run_id']}: {run['stage']} / {run['campaign_state']} / {run['qa_verdict']}")
    elif args.command == "show":
        print(json.dumps(store.get_run(args.run_id), indent=2))
    elif args.command == "report":
        output = write_lifecycle_report(store.get_run(args.run_id), args.output)
        print(output)


if __name__ == "__main__":
    main()

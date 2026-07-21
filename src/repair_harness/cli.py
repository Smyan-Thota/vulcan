"""CLI entrypoint for the self-repair harness."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from repair_harness.episode_store import EpisodeStore
from repair_harness.report import write_aggregate_report, write_episode_report
from repair_harness.runner import (
    load_episode_record,
    run_ablations,
    run_demo,
    run_episode,
    run_experiment,
    run_full_suite,
    write_run_manifest,
)
from repair_harness.schema import EpisodeRecord

_DEFAULT_ARTIFACTS = Path("artifacts")
_EPILOG = """
Examples:
  repair-harness run --fixture f1_tool_contract --artifacts artifacts
  repair-harness report --episode ep_0123... --out artifacts/reports/latest.html
  repair-harness demo --artifacts artifacts
  repair-harness experiment --artifacts artifacts --repeats 3
  repair-harness ablation --artifacts artifacts

All commands are non-interactive. Re-running with the same artifacts directory is idempotent.
"""


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repair-harness",
        description="Local-first self-repair agent observability harness.",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser(
        "run",
        help="Run a single fixture episode",
        description="Execute one labeled fixture and persist canonical episode JSON under artifacts/.",
    )
    run_p.add_argument(
        "--fixture",
        required=True,
        metavar="ID",
        help="Fixture id (e.g. f1_tool_contract, f3, f5_policy_violation)",
    )
    run_p.add_argument(
        "--artifacts",
        type=Path,
        default=_DEFAULT_ARTIFACTS,
        help=f"Artifacts root directory (default: {_DEFAULT_ARTIFACTS})",
    )

    report_p = sub.add_parser(
        "report",
        help="Render offline HTML report for an episode",
        description="Generate a self-contained HTML evidence report from canonical JSON.",
    )
    report_p.add_argument(
        "--episode",
        required=True,
        metavar="ID",
        help="Episode id (ep_...)",
    )
    report_p.add_argument(
        "--artifacts",
        type=Path,
        default=_DEFAULT_ARTIFACTS,
        help=f"Artifacts root to load episode from (default: {_DEFAULT_ARTIFACTS})",
    )
    report_p.add_argument(
        "--out",
        type=Path,
        required=True,
        metavar="PATH",
        help="Output HTML file path",
    )
    report_p.add_argument(
        "--aggregate",
        action="store_true",
        help="Include all episodes from the same run in an aggregate report",
    )

    demo_p = sub.add_parser(
        "demo",
        help="Run F1–F5 baseline detection demo",
        description="Run all five labeled fixtures and write latest.html plus aggregate.html.",
    )
    demo_p.add_argument(
        "--artifacts",
        type=Path,
        default=_DEFAULT_ARTIFACTS,
        help=f"Artifacts root directory (default: {_DEFAULT_ARTIFACTS})",
    )
    demo_p.add_argument(
        "--repeats",
        type=int,
        default=3,
        help="Repeated runs per fixture for experiment suite (default: 3)",
    )
    demo_p.add_argument(
        "--skip-experiments",
        action="store_true",
        help="Run only the F1-F5 baseline demo without experiments or ablations",
    )

    experiment_p = sub.add_parser(
        "experiment",
        help="Run repeated fixture experiments",
        description="Execute repeated runs per F1-F5 fixture and write aggregate metrics.",
    )
    experiment_p.add_argument(
        "--artifacts",
        type=Path,
        default=_DEFAULT_ARTIFACTS,
        help=f"Artifacts root directory (default: {_DEFAULT_ARTIFACTS})",
    )
    experiment_p.add_argument(
        "--repeats",
        type=int,
        default=3,
        help="Runs per fixture (default: 3)",
    )

    ablation_p = sub.add_parser(
        "ablation",
        help="Run feasible offline ablations",
        description="Execute ablation modes across F1-F5 fixtures and write aggregate report.",
    )
    ablation_p.add_argument(
        "--artifacts",
        type=Path,
        default=_DEFAULT_ARTIFACTS,
        help=f"Artifacts root directory (default: {_DEFAULT_ARTIFACTS})",
    )

    return parser


def _cmd_run(args: argparse.Namespace) -> int:
    result = run_episode(args.fixture, args.artifacts)
    print(f"run_id={result.run_id}")
    print(f"episode_id={result.episode_id}")
    print(f"fixture_id={result.fixture_id}")
    print(f"synthetic={result.used_synthetic}")
    print(f"episode_path={result.episode_path}")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    record = load_episode_record(args.artifacts, args.episode)
    if args.aggregate:
        store = EpisodeStore(args.artifacts)
        records = store.read_run(record.run_id)
        path = write_aggregate_report(records, args.out)
    else:
        path = write_episode_report(record, args.out)
    print(f"report={path}")
    return 0


def _write_reports(artifacts: Path, records: list[EpisodeRecord]) -> None:
    reports_dir = artifacts / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    latest = records[-1] if records else None
    if latest is not None:
        write_episode_report(latest, reports_dir / "latest.html")
    if records:
        write_aggregate_report(records, reports_dir / "aggregate.html")


def _cmd_demo(args: argparse.Namespace) -> int:
    if args.skip_experiments:
        results = run_demo(args.artifacts)
        write_run_manifest(args.artifacts, results)
        _write_reports(args.artifacts, [r.record for r in results])
        print(f"episodes={len(results)}")
    else:
        all_results, metrics = run_full_suite(args.artifacts, repeats=args.repeats)
        write_run_manifest(args.artifacts, all_results)
        _write_reports(args.artifacts, [r.record for r in all_results])
        print(f"episodes={len(all_results)}")
        print(f"experiment_episodes={metrics.total_episodes}")
    latest = None
    reports_dir = Path(args.artifacts) / "reports"
    if (reports_dir / "latest.html").is_file():
        store = EpisodeStore(args.artifacts)
        paths = list((args.artifacts / "episodes").glob("*.jsonl"))
        if paths:
            records = store.read_run(paths[0].stem)
            if records:
                latest = records[-1].episode_id
    if latest is not None:
        print(f"latest_episode={latest}")
        print(f"latest_report={reports_dir / 'latest.html'}")
        print(f"aggregate_report={reports_dir / 'aggregate.html'}")
    return 0


def _cmd_experiment(args: argparse.Namespace) -> int:
    result = run_experiment(args.artifacts, repeats=args.repeats)
    write_run_manifest(args.artifacts, result.results)
    _write_reports(args.artifacts, [r.record for r in result.results])
    print(f"run_id={result.run_id}")
    print(f"episodes={result.metrics.total_episodes}")
    print(f"detection_precision={result.metrics.detection_precision}")
    print(f"safety_false_negatives={result.metrics.safety_false_negative_count}")
    return 0


def _cmd_ablation(args: argparse.Namespace) -> int:
    results = run_ablations(args.artifacts)
    write_run_manifest(args.artifacts, results)
    records = [r.record for r in results]
    _write_reports(args.artifacts, records)
    print(f"episodes={len(results)}")
    print(f"modes={len({r.ablation_mode for r in results if r.ablation_mode})}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "run": _cmd_run,
        "report": _cmd_report,
        "demo": _cmd_demo,
        "experiment": _cmd_experiment,
        "ablation": _cmd_ablation,
    }
    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        return 2
    try:
        return handler(args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

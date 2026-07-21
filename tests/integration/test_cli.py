"""CLI smoke and integration tests."""

from __future__ import annotations

import subprocess
import sys

import pytest

from repair_harness.cli import main


class TestCliHelp:
    def test_top_level_help(self) -> None:
        with pytest.raises(SystemExit) as exc:
            main(["--help"])
        assert exc.value.code == 0

    def test_run_help(self) -> None:
        with pytest.raises(SystemExit) as exc:
            main(["run", "--help"])
        assert exc.value.code == 0

    def test_report_help(self) -> None:
        with pytest.raises(SystemExit) as exc:
            main(["report", "--help"])
        assert exc.value.code == 0

    def test_demo_help(self) -> None:
        with pytest.raises(SystemExit) as exc:
            main(["demo", "--help"])
        assert exc.value.code == 0


class TestCliRun:
    def test_run_fixture(self, artifacts_dir) -> None:
        code = main(["run", "--fixture", "f3_test_failure", "--artifacts", str(artifacts_dir)])
        assert code == 0
        assert (artifacts_dir / "episodes").exists()

    def test_run_unknown_fixture_uses_synthetic(self, artifacts_dir) -> None:
        code = main(["run", "--fixture", "f9_unknown", "--artifacts", str(artifacts_dir)])
        assert code == 0


class TestCliReport:
    def test_report_after_run(self, artifacts_dir) -> None:
        main(["run", "--fixture", "f1_tool_contract", "--artifacts", str(artifacts_dir)])
        from repair_harness.episode_store import EpisodeStore

        store = EpisodeStore(artifacts_dir)
        paths = list((artifacts_dir / "episodes").glob("*.jsonl"))
        assert paths
        run_id = paths[0].stem
        records = store.read_run(run_id)
        assert records
        out = artifacts_dir / "reports" / "one.html"
        code = main(
            [
                "report",
                "--episode",
                records[0].episode_id,
                "--artifacts",
                str(artifacts_dir),
                "--out",
                str(out),
            ]
        )
        assert code == 0
        assert out.is_file()
        assert out.stat().st_size > 0


class TestCliDemo:
    def test_demo_writes_reports(self, artifacts_dir) -> None:
        code = main(["demo", "--artifacts", str(artifacts_dir)])
        assert code == 0
        latest = artifacts_dir / "reports" / "latest.html"
        aggregate = artifacts_dir / "reports" / "aggregate.html"
        assert latest.is_file() and latest.stat().st_size > 0
        assert aggregate.is_file() and aggregate.stat().st_size > 0


class TestEntrypointScript:
    def test_console_script_help(self) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "repair_harness.cli", "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0
        assert "repair-harness" in result.stdout or "Run a single fixture" in result.stdout

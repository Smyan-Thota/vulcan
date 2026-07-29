"""Tests for the live-LLM proposer (P8.4).

One sabotage chaos bundle (SABOTAGE_STEP at step 1, blamed on step 1) is built
and attributed once per module, mirroring the P8.1/P8.3 tests. The gated test
makes exactly one live model call and, when a proposal comes back, feeds it to
``attempt_repair`` and asserts acceptance; if the model abstains or returns a
bad patch this run, the pipeline reports it honestly (skip, not a failure).
The non-gated tests pin the abstention discipline with no key and no network:
a missing key or unreachable endpoint or a stubbed bad 200 body all yield
``None`` without raising.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
import pytest

from vulcan_continuum.ccr.attribution import (
    CausalAttributionRecord,
    attribute_by_drop,
)
from vulcan_continuum.ccr.chaos import ChaosOperator, build_chaos_run
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.proposers.live_llm import (
    LIVE_LLM_PROPOSER_ID,
    LiveLlmProposer,
    _resolve_credentials,
)
from vulcan_continuum.ccr.proposers.protocol import RepairProposer
from vulcan_continuum.ccr.recorder import FIXTURES_ROOT
from vulcan_continuum.ccr.repair_engine import attempt_repair
from vulcan_continuum.ccr.repair_types import RepairPatch

_F3_ROOT = FIXTURES_ROOT / "f3_test_failure"
_CORRECTED_COUNTER = "def increment(value: int) -> int:\n    return value + 1\n"

_KEY_ENV_ORDER = ("CSR_LLM_API_KEY", "GLM_API_KEY", "KIMI_API_KEY")


def _live_key_present() -> bool:
    """True iff a live key is resolvable in the current environment."""
    return any(os.environ.get(var) for var in _KEY_ENV_ORDER)


def _stub_response(content: str) -> httpx.Response:
    """A 200 chat-completion response carrying *content* as the assistant message."""
    return httpx.Response(
        200,
        json={
            "id": "chatcmpl-stub",
            "object": "chat.completion",
            "model": "glm-4.7",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
        },
    )


@pytest.fixture(scope="module")
def manifest() -> dict[str, object]:
    """The real F3 fixture manifest (allowlist: src/counter.py, tests/...)."""
    return json.loads((_F3_ROOT / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def sabotage_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The ONE sabotage bundle for this module: SABOTAGE_STEP at step 1."""
    bundle_dir = tmp_path_factory.mktemp("sabotage_bundle")
    build_chaos_run(
        "f3",
        bundle_dir,
        operator=ChaosOperator.SABOTAGE_STEP,
        target_step=1,
        seed=0,
    )
    return bundle_dir


@pytest.fixture(scope="module")
def sabotage_tape_digest(sabotage_bundle: Path) -> str:
    tape, _store = load_tape_from_bundle(sabotage_bundle)
    return tape.tape_digest()


@pytest.fixture(scope="module")
def sabotage_attribution(
    sabotage_bundle: Path, tmp_path_factory: pytest.TempPathFactory
) -> CausalAttributionRecord:
    """Drop-attribution over the sabotage bundle, computed once; blames step 1."""
    record = attribute_by_drop(
        sabotage_bundle,
        tmp_path_factory.mktemp("sabotage_attribution_work"),
        fixture_root=_F3_ROOT,
    )
    assert record.blamed_step == 1
    return record


def test_conforms_to_the_repair_proposer_protocol() -> None:
    proposer: RepairProposer = LiveLlmProposer()
    assert isinstance(proposer, RepairProposer)
    assert proposer.proposer_id == LIVE_LLM_PROPOSER_ID == "live_llm_v1"


def test_missing_key_abstains_without_http_call(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # No key anywhere: resolution returns None and propose abstains before any
    # HTTP attempt. Construction never raises on a missing key.
    for var in _KEY_ENV_ORDER:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.delenv("CSR_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("CSR_LLM_MODEL", raising=False)

    proposer = LiveLlmProposer()
    # Sentinel: if propose() tried to build a client, this would force a real
    # call; the assert below confirms it never reached the network.
    proposer._transport = None  # noqa: SLF001 - intentional test seam

    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_abstains_when_attribution_abstains(
    sabotage_bundle: Path,
    sabotage_tape_digest: str,
    manifest: dict[str, object],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A fake key is resolvable, but blame is None: the proposer must abstain
    # without making any API call.
    monkeypatch.setenv("CSR_LLM_API_KEY", "fake-key-for-no-call-test")
    abstained = CausalAttributionRecord(tape_digest=sabotage_tape_digest)
    proposer = LiveLlmProposer()

    def _fail_if_called(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("no API call should be made when blame is None")

    monkeypatch.setattr(httpx, "Client", _fail_if_called)

    proposal = proposer.propose(
        sabotage_bundle,
        abstained,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_unreachable_endpoint_abstains_without_raising(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A real httpx call to a dead port with a tiny timeout: the connection
    # error is converted into an abstention, never a crash.
    monkeypatch.setenv("CSR_LLM_API_KEY", "fake-key-for-unreachable-test")
    proposer = LiveLlmProposer(
        base_url="http://127.0.0.1:1", timeout_s=0.05
    )

    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_stubbed_bad_body_abstains(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A stubbed 200 response whose body carries zero repair blocks: the
    # proposer parses it honestly and abstains.
    monkeypatch.setenv("CSR_LLM_API_KEY", "fake-key-for-stub-test")

    def handler(_request: httpx.Request) -> httpx.Response:
        return _stub_response("I could not determine a safe repair from this tape.")

    proposer = LiveLlmProposer()
    proposer._transport = httpx.MockTransport(handler)  # noqa: SLF001

    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is None


def test_stubbed_good_body_closes_the_loop(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    sabotage_tape_digest: str,
    manifest: dict[str, object],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A stubbed 200 response carrying the F3 fix in exactly one repair block:
    # the parsed proposal binds to the real tape digest / blamed step and all
    # four acceptance gates pass. This proves the live adapter wires the
    # shared prompt builder and parser correctly without a real model.
    monkeypatch.setenv("CSR_LLM_API_KEY", "fake-key-for-good-stub-test")
    block = (
        "```repair path=src/counter.py\n"
        "def increment(value: int) -> int:\n"
        "    return value + 1\n"
        "\n"
        "```"
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return _stub_response(block)

    proposer = LiveLlmProposer()
    proposer._transport = httpx.MockTransport(handler)  # noqa: SLF001

    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    assert proposal is not None
    assert proposal.patches == (
        RepairPatch(file_relpath="src/counter.py", new_content=_CORRECTED_COUNTER),
    )
    assert proposal.tape_digest == sabotage_tape_digest
    assert proposal.blamed_step == sabotage_attribution.blamed_step == 1
    assert proposal.proposer_id == LIVE_LLM_PROPOSER_ID

    outcome = attempt_repair(
        sabotage_bundle,
        proposal,
        sabotage_attribution,
        tmp_path / "repair",
        fixture_root=_F3_ROOT,
    )
    assert outcome.accepted is True
    assert [gate.passed for gate in outcome.gates] == [True, True, True, True]


def test_env_resolution_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    # GLM path: CSR key -> GLM base/model defaults.
    monkeypatch.setenv("CSR_LLM_API_KEY", "csr-key")
    for var in ("GLM_API_KEY", "KIMI_API_KEY", "CSR_LLM_BASE_URL", "CSR_LLM_MODEL"):
        monkeypatch.delenv(var, raising=False)
    creds = _resolve_credentials(None, None, None)
    assert creds == ("csr-key", "https://open.bigmodel.cn/api/paas/v4", "glm-4.7")

    # Kimi path: key from KIMI_API_KEY -> Kimi base/model defaults.
    monkeypatch.delenv("CSR_LLM_API_KEY", raising=False)
    monkeypatch.delenv("GLM_API_KEY", raising=False)
    monkeypatch.setenv("KIMI_API_KEY", "kimi-key")
    creds = _resolve_credentials(None, None, None)
    assert creds == ("kimi-key", "https://api.moonshot.ai/v1", "kimi-k2-0905-preview")

    # Explicit constructor args override env; the Kimi base/model defaults
    # apply only when the key came from KIMI_API_KEY, so an explicit key uses
    # the GLM base default while an explicit model wins outright.
    creds = _resolve_credentials("explicit-key", None, "custom-model")
    assert creds == ("explicit-key", "https://open.bigmodel.cn/api/paas/v4", "custom-model")

    # Explicit base URL overrides the Kimi default even with a Kimi-sourced key.
    creds = _resolve_credentials(None, "https://custom.example/v1", None)
    assert creds == ("kimi-key", "https://custom.example/v1", "kimi-k2-0905-preview")

    # No key at all -> None (abstain), never an exception.
    for var in _KEY_ENV_ORDER:
        monkeypatch.delenv(var, raising=False)
    assert _resolve_credentials(None, None, None) is None


@pytest.mark.skipif(
    not _live_key_present(),
    reason="no CSR_LLM_API_KEY/GLM_API_KEY/KIMI_API_KEY set in the environment",
)
def test_live_proposal_closes_the_loop(
    sabotage_bundle: Path,
    sabotage_attribution: CausalAttributionRecord,
    manifest: dict[str, object],
    tmp_path: Path,
) -> None:
    # Exactly one live model call. If the model abstains or returns a bad patch
    # this run, the pipeline reports it honestly (skip), not a failure; the
    # strict accept assertion applies only when a proposal IS returned.
    proposer = LiveLlmProposer()

    proposal = proposer.propose(
        sabotage_bundle,
        sabotage_attribution,
        tmp_path / "propose",
        manifest=manifest,
    )

    if proposal is None:
        pytest.skip("model abstained this run")

    outcome = attempt_repair(
        sabotage_bundle,
        proposal,
        sabotage_attribution,
        tmp_path / "repair",
        fixture_root=_F3_ROOT,
    )
    assert outcome.accepted is True

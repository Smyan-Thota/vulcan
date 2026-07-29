"""CSR live-LLM proposer (P8.4).

A live model behind the same
:class:`~vulcan_continuum.ccr.proposers.protocol.RepairProposer` protocol as
the recorded adapter: instead of replaying a completion from disk, it makes
exactly one OpenAI-compatible chat-completions call to a configured endpoint
(GLM by default, Kimi when the key comes from ``KIMI_API_KEY``), then parses
the assistant message with the same strict fenced-block grammar as the
recorded proposer. Everything else in the pipeline is unchanged.

Abstention discipline mirrors the recorded proposer exactly: ``propose``
returns ``None`` when the attribution abstains (``blamed_step is None`` — no
API call is made), when no API key is resolvable (a missing key is a normal
operating condition, never a construction error), on any httpx exception or
non-2xx status or malformed payload, when the message carries zero or
multiple repair blocks, when the block path is hard-forbidden or fails the
:class:`RepairPatch` validator, or when the parsed path falls outside the
blamed step's footprint. Exactly one API call per ``propose`` — retries double
cost, so there are none.

Environment contract (read at ``propose`` time, never at construction):

- API key: constructor arg ``api_key``, else env ``CSR_LLM_API_KEY``, else env
  ``GLM_API_KEY``, else env ``KIMI_API_KEY``. None found -> abstain.
- Base URL: constructor arg, else env ``CSR_LLM_BASE_URL``, else default
  ``https://open.bigmodel.cn/api/paas/v4`` (z.ai GLM). When the key came from
  ``KIMI_API_KEY`` and no explicit base URL is given, default
  ``https://api.moonshot.ai/v1`` instead.
- Model: constructor arg, else env ``CSR_LLM_MODEL``, else default ``glm-4.7``;
  when the key came from ``KIMI_API_KEY`` and no explicit model is given,
  default ``kimi-k2-0905-preview``.

Security: the API key is read from the environment, never hardcoded, never
written to any file, never logged, never placed in any rationale/prompt/proposal
field, and sent only to the configured endpoint's ``Authorization`` header.

Context: src/vulcan_continuum/ccr/proposers/live_llm.py — live-LLM proposer.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

import httpx
from pydantic import ValidationError

from vulcan_continuum.ccr.attribution import CausalAttributionRecord
from vulcan_continuum.ccr.proof_bundle import load_tape_from_bundle
from vulcan_continuum.ccr.proposers.protocol import build_repair_prompt
from vulcan_continuum.ccr.proposers.recorded_llm import parse_repair_completion
from vulcan_continuum.ccr.repair_types import (
    FORBIDDEN_PATH_PARTS,
    RepairPatch,
    RepairProposal,
)
from vulcan_continuum.ccr.state import step_footprint

LIVE_LLM_PROPOSER_ID = "live_llm_v1"

_GLM_BASE_URL = "https://open.bigmodel.cn/api/paas/v4"
_KIMI_BASE_URL = "https://api.moonshot.ai/v1"
_GLM_DEFAULT_MODEL = "glm-4.7"
_KIMI_DEFAULT_MODEL = "kimi-k2-0905-preview"

_KEY_ENV_ORDER = ("CSR_LLM_API_KEY", "GLM_API_KEY", "KIMI_API_KEY")


def _resolve_credentials(
    api_key: str | None,
    base_url: str | None,
    model: str | None,
) -> tuple[str, str, str] | None:
    """Resolve (key, base_url, model) from args then env, or None if no key."""
    if api_key is not None:
        key, source = api_key, "explicit"
    else:
        key, source = None, None
        for var in _KEY_ENV_ORDER:
            value = os.environ.get(var)
            if value:
                key, source = value, "kimi" if var == "KIMI_API_KEY" else "glm"
                break
        if key is None:
            return None

    if base_url is not None:
        resolved_base = base_url
    else:
        env_base = os.environ.get("CSR_LLM_BASE_URL")
        if env_base:
            resolved_base = env_base
        elif source == "kimi":
            resolved_base = _KIMI_BASE_URL
        else:
            resolved_base = _GLM_BASE_URL

    if model is not None:
        resolved_model = model
    else:
        env_model = os.environ.get("CSR_LLM_MODEL")
        if env_model:
            resolved_model = env_model
        elif source == "kimi":
            resolved_model = _KIMI_DEFAULT_MODEL
        else:
            resolved_model = _GLM_DEFAULT_MODEL

    return key, resolved_base, resolved_model


def _tape_summary(tape_steps: tuple) -> str:
    """One ``step N: <command> -> exit <code>`` line per recorded step."""
    return "\n".join(
        f"step {step.sequence_no}: {step.command} -> exit {step.exit_code}"
        for step in tape_steps
    )


def _visible_test_content(workspace: Path) -> str:
    """Concatenate every ``tests/**/*.py`` file in a reconstructed workspace.

    The recorded workspace only ever holds the visible tests; the second
    oracle's extra cases live in a throwaway temp copy the proposer never sees.
    """
    tests_dir = workspace / "tests"
    if not tests_dir.is_dir():
        return ""
    chunks: list[str] = []
    for path in sorted(tests_dir.rglob("*.py")):
        if path.is_file():
            chunks.append(path.read_text(encoding="utf-8"))
    return "\n\n".join(chunks)


class LiveLlmProposer:
    """One live OpenAI-compatible model behind the CSR proposer protocol."""

    proposer_id: str = LIVE_LLM_PROPOSER_ID

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout_s: float = 60.0,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url
        self._model = model
        self._timeout_s = timeout_s
        # Test seam: tests may set an httpx.MockTransport to stub responses.
        self._transport = None

    def propose(
        self,
        bundle_dir: Path,
        attribution: CausalAttributionRecord,
        work_dir: Path,
        *,
        manifest: Mapping[str, object],
    ) -> RepairProposal | None:
        """Make one live model call and bind its parsed patch, or abstain."""
        if attribution.blamed_step is None:
            return None
        blamed_step = attribution.blamed_step

        credentials = _resolve_credentials(self._api_key, self._base_url, self._model)
        if credentials is None:
            return None
        key, base_url, model = credentials

        tape, store = load_tape_from_bundle(bundle_dir)
        footprint = step_footprint(
            tape, store, work_dir / "footprint", step=blamed_step
        )
        footprint_paths = [delta.file_relpath for delta in footprint]

        # The footprint prefix-replay reconstructed the blamed step's workspace
        # at work_dir/footprint/after/ws; reuse it to read the visible test.
        visible = _visible_test_content(work_dir / "footprint" / "after" / "ws")
        prompt = build_repair_prompt(
            _tape_summary(tape.steps), footprint_paths, visible
        )

        content = self._call_model(key, base_url, model, prompt)
        if content is None:
            return None

        parsed = parse_repair_completion(content)
        if parsed is None:
            return None
        relpath, new_content = parsed

        if any(part in FORBIDDEN_PATH_PARTS for part in Path(relpath).parts):
            return None

        try:
            patch = RepairPatch(file_relpath=relpath, new_content=new_content)
        except ValidationError:
            return None

        if patch.file_relpath not in set(footprint_paths):
            return None

        return RepairProposal(
            tape_digest=tape.tape_digest(),
            blamed_step=blamed_step,
            proposer_id=self.proposer_id,
            rationale=(
                f"live LLM completion proposes replacing "
                f"{patch.file_relpath} to repair blamed step {blamed_step}"
            ),
            patches=(patch,),
        )

    def _call_model(
        self,
        key: str,
        base_url: str,
        model: str,
        prompt: str,
    ) -> str | None:
        """One POST to {base_url}/chat/completions; content or None on any failure."""
        headers = {"Authorization": f"Bearer {key}"}
        body = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
        }
        try:
            with httpx.Client(
                timeout=self._timeout_s, transport=self._transport
            ) as client:
                response = client.post(
                    f"{base_url}/chat/completions", headers=headers, json=body
                )
        except httpx.HTTPError:
            return None
        if response.status_code // 100 != 2:
            return None
        try:
            payload = response.json()
            content = payload["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            return None
        if not isinstance(content, str):
            return None
        return content

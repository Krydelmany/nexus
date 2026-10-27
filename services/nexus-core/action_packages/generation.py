"""Runs one LLM generation at a time in the background and reports each stage.

A generation calls a real LLM (cost). It starts only from an explicit request
(the Desktop button); the chat's tools cannot reach it. Code a person pastes
waits in the same queue and goes through the same checks, without any LLM. So
does a proposal: the LLM turning a person's request into a contract.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

from .candidates import ActionCandidateStore, CandidateError
from .pasted import check_pasted
from .proposal import SYSTEM_PROMPT as PROPOSAL_PROMPT
from .proposal import propose, write_record
from .synthesis import MAX_REPAIRS, SYSTEM_PROMPT, synthesize


GENERATION_TEMPERATURE = 0.2
GENERATION_TIMEOUT_S = 300.0

logger = logging.getLogger(__name__)

# (provider_id, model) -> provider; None means "what the chat uses".
ProviderFactory = Callable[[str | None, str | None], Any]
Broadcast = Callable[[dict[str, Any]], Awaitable[None]]


def default_provider_factory(provider_id: str | None = None, model: str | None = None):
    from llm_providers.config import get_provider

    provider = get_provider(provider_id, model=model)
    # The chat default (90 s) is too short for writing a whole backend; the HTTP
    # client is created lazily, so overriding before the first call takes effect.
    if hasattr(provider, "timeout"):
        provider.timeout = GENERATION_TIMEOUT_S
    return provider


class GenerationRunner:
    def __init__(self, store: ActionCandidateStore, broadcast: Broadcast,
                 provider_factory: ProviderFactory = default_provider_factory,
                 proposal_broadcast: Broadcast | None = None):
        self._store = store
        self._broadcast = broadcast
        self._proposal_broadcast = proposal_broadcast
        self._provider_factory = provider_factory
        self._task: asyncio.Task | None = None
        self.running_run_id: str | None = None

    @property
    def busy(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self, plugin_id: str, provider_id: str | None = None, model: str | None = None) -> str:
        run_dir = self._reserve(plugin_id)
        self._task = asyncio.create_task(self._run(plugin_id, run_dir, provider_id, model))
        return run_dir.name

    def start_pasted(self, plugin_id: str, code: str) -> str:
        run_dir = self._reserve(plugin_id)
        self._task = asyncio.create_task(self._check(plugin_id, run_dir, code))
        return run_dir.name

    def start_proposal(self, request: str, provider_id: str | None = None, model: str | None = None) -> str:
        """The LLM turns a person's request into a contract proposal (no code)."""
        if self.busy:
            raise CandidateError("generation-running", "Outra versão ainda está sendo preparada. Espere terminar.")
        run_dir = self._store.new_proposal_dir()
        self.running_run_id = run_dir.name
        self._task = asyncio.create_task(self._propose(request, run_dir, provider_id, model))
        return run_dir.name

    def _reserve(self, plugin_id: str):
        if self.busy:
            raise CandidateError("generation-running", "Outra versão ainda está sendo preparada. Espere terminar.")
        run_dir = self._store.new_run_dir(plugin_id)
        self.running_run_id = run_dir.name
        return run_dir

    async def _progress(self, provenance: dict[str, Any]) -> None:
        await self._broadcast(self._store.summary(provenance))

    async def wait(self) -> None:
        if self._task is not None:
            await asyncio.gather(self._task, return_exceptions=True)

    async def _run(self, plugin_id: str, run_dir, provider_id: str | None, model: str | None) -> None:
        provider = None
        try:
            provider = self._provider_factory(provider_id, model)

            async def generate(messages):
                return await provider.generate(system=SYSTEM_PROMPT, messages=messages,
                                               temperature=GENERATION_TEMPERATURE)

            await synthesize(
                plugin_id, generate, run_dir,
                # The chosen id, not provider.name: OpenCode Go runs on the OpenAI-compatible adapter.
                provider_label=f"{provider_id or provider.name}:{provider.model_label()}",
                params={"temperature": GENERATION_TEMPERATURE, "max_repairs": MAX_REPAIRS,
                        "timeout_seconds": GENERATION_TIMEOUT_S},
                progress=self._progress,
                contract=self._store.contract_dir(plugin_id),
            )
        except Exception as exc:
            # Configuration problems (no API key, bad provider) never reach the model;
            # keep the run readable instead of leaving it "writing" or invisible.
            logger.exception("action package generation failed before completing")
            await self._abort(plugin_id, run_dir, exc, "aborted-provider-error")
        finally:
            self.running_run_id = None
            if provider is not None and hasattr(provider, "aclose"):
                await provider.aclose()

    async def _propose(self, request: str, run_dir, provider_id: str | None, model: str | None) -> None:
        provider = None

        async def report(provenance: dict[str, Any]) -> None:
            if self._proposal_broadcast is not None:
                await self._proposal_broadcast(self._store.proposal_summary(provenance))

        try:
            provider = self._provider_factory(provider_id, model)

            async def generate(messages):
                return await provider.generate(system=PROPOSAL_PROMPT, messages=messages,
                                               temperature=GENERATION_TEMPERATURE)

            await propose(
                request, generate, run_dir,
                taken_ids=self._store.taken_contract_ids(),
                provider_label=f"{provider_id or provider.name}:{provider.model_label()}",
                params={"temperature": GENERATION_TEMPERATURE, "max_repairs": MAX_REPAIRS,
                        "timeout_seconds": GENERATION_TIMEOUT_S},
                progress=report,
            )
        except Exception as exc:
            logger.exception("action package proposal failed before completing")
            run_dir.mkdir(parents=True, exist_ok=True)
            try:
                record = self._store.proposal(run_dir.name)
            except CandidateError:
                record = {"proposal_id": run_dir.name, "request": request.strip(), "attempts": [],
                          "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            record["status"] = "aborted-provider-error"
            record["error"] = f"{type(exc).__name__}: {exc}"[:300]
            write_record(run_dir, record)
            await report(record)
        finally:
            self.running_run_id = None
            if provider is not None and hasattr(provider, "aclose"):
                await provider.aclose()

    async def _check(self, plugin_id: str, run_dir, code: str) -> None:
        try:
            await check_pasted(plugin_id, code, run_dir, progress=self._progress,
                               contract=self._store.contract_dir(plugin_id))
        except Exception as exc:
            logger.exception("checking pasted action package code failed before completing")
            await self._abort(plugin_id, run_dir, exc, "aborted-host-error", author="human")
        finally:
            self.running_run_id = None

    async def _abort(self, plugin_id: str, run_dir, exc: Exception, status: str,
                     author: str = "llm") -> None:
        run_dir.mkdir(parents=True, exist_ok=True)
        try:
            record = self._store.provenance(run_dir.name)
        except CandidateError:
            record = {"run_id": run_dir.name, "plugin_id": plugin_id, "attempts": [],
                      "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        record.setdefault("author", author)
        record["status"] = status
        record["error"] = f"{type(exc).__name__}: {exc}"[:300]
        (run_dir / "provenance.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        await self._broadcast(self._store.summary(record))

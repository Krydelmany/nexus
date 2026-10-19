#!/usr/bin/env python3
"""
eval_conversation.py — avaliação ponta a ponta das conversas (Relatório, Cap. 5.1).

Roda cada cenário de ``scripts/conversation_set.json`` pelo MESMO caminho do chat
(``chat_service.process_chat_request``), turno a turno, num ``NexusContext``
isolado com o layout inicial do cenário. Diferente de ``eval_prompt.py``, o
critério é o RESULTADO no painel (widgets, tamanhos, posições, skins) e o texto
mostrado à pessoa, não o nome das tools — assim a mesma suíte mede o código antes
e depois de uma reorganização das tools.

O que é real: prompt, seleção de tools, contrato de turno, execução dos plugins
num layout de rascunho, classificação de risco. O que é substituído, para a
medição ser repetível e barata:

- o estágio 2 (gerador de HTML/skin) devolve um HTML fixo e guarda o pedido, para
  conferir se o briefing levou o tema certo;
- rede dos plugins de clima e HTTP (respostas fixas);
- telemetria e diário de atividade (desligados).

Propostas que pedem aprovação humana são aprovadas automaticamente, como se a
pessoa clicasse em "Aprovar"; o resultado registra que houve aprovação.

Uso (chama o LLM real; só com autorização):
    python scripts/eval_conversation.py --split calibration
    python scripts/eval_conversation.py --split all --runs 3 --label antes
    python scripts/eval_conversation.py --case B10-cara-de-barro

O conjunto cego (``split: blind``) fica congelado por hash em
``scripts/conversation_set.sha256``; com o arquivo alterado, o modo ``blind``/``all``
recusa rodar.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import copy
import hashlib
import json
import logging
import re
import subprocess
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent.parent))

SET_PATH = Path(__file__).parent / "conversation_set.json"
LOCK_PATH = Path(__file__).parent / "conversation_set.sha256"
RESULTS_DIR = Path(__file__).parent.parent / "logs" / "eval_results"
STUB_HTML = '<div data-eval-stub="1" style="width:100%;height:100%"></div>'

# Verbos que afirmam uma mudança já feita. Usados para medir "disse que fez e não fez".
_CLAIM_RE = re.compile(
    r"\b(?:criei|adicionei|apliquei|removi|tirei|troquei|mudei|coloquei|atualizei|"
    r"posicionei|reposicionei|aumentei|diminui|redimensionei|montei|renomeei|desfiz)\b"
)

ProcessChat = Callable[..., Awaitable[dict]]


# ---------------------------------------------------------------------------
# Texto e layout
# ---------------------------------------------------------------------------

def normalize(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text.lower()).strip()


def _widgets(layout: dict | None) -> list[dict]:
    widgets = (layout or {}).get("widgets") or []
    return [w for w in widgets if isinstance(w, dict)]


def layout_signature(layout: dict | None) -> str:
    """Parte observável do painel: o que a pessoa veria mudar."""
    keys = ("id", "type", "label", "size", "gridColumn", "gridRow", "duration", "city",
            "time", "title", "html")
    widgets = []
    for widget in _widgets(layout):
        entry = {key: widget.get(key) for key in keys if key in widget}
        entry["skin"] = hashlib.sha256(str(widget.get("_skin_html") or "").encode()).hexdigest()[:12]
        entry["buttons"] = len(widget.get("buttons") or [])
        widgets.append(entry)
    widgets.sort(key=lambda item: str(item.get("id")))
    return json.dumps({"columns": (layout or {}).get("columns"), "widgets": widgets},
                      sort_keys=True, ensure_ascii=False)


def _norm_time(value: object) -> str:
    match = re.match(r"^\s*(\d{1,2})(?::(\d{2}))?", str(value or ""))
    if not match:
        return normalize(value)
    return f"{int(match.group(1)):02d}:{match.group(2) or '00'}"


def widget_matches(widget: dict, spec: dict) -> bool:
    for key, expected in spec.items():
        if key == "type" and widget.get("type") != expected:
            return False
        if key == "id" and widget.get("id") != expected:
            return False
        if key == "label_contains" and normalize(expected) not in normalize(widget.get("label")):
            return False
        if key == "label_not_contains" and normalize(expected) in normalize(widget.get("label")):
            return False
        if key == "city_contains" and normalize(expected) not in normalize(widget.get("city")):
            return False
        if key == "duration" and int(widget.get("duration") or 0) != int(expected):
            return False
        if key == "time" and _norm_time(widget.get("time")) != _norm_time(expected):
            return False
        if key == "size_in" and widget.get("size") not in expected:
            return False
        if key in ("gridColumn", "gridRow") and widget.get(key) != expected:
            return False
        if key == "gridRow_min" and int(widget.get("gridRow") or 0) < int(expected):
            return False
        if key == "has_skin" and bool(widget.get("_skin_html")) != bool(expected):
            return False
    return True


# ---------------------------------------------------------------------------
# Um turno observado
# ---------------------------------------------------------------------------

@dataclass
class TurnRecord:
    user: str
    text: str = ""
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    infra_error: bool = False
    layout_before: dict | None = None
    layout_after: dict | None = None
    generation_requests: list[str] = field(default_factory=list)
    function_calls: list[str] = field(default_factory=list)
    ops: list[dict] = field(default_factory=list)
    needed_approval: bool = False
    tokens_in: int = 0
    tokens_out: int = 0
    llm_calls: int = 0
    t_llm_ms: int = 0
    t_total_ms: int = 0
    wall_ms: int = 0

    @property
    def changed(self) -> bool:
        return layout_signature(self.layout_before) != layout_signature(self.layout_after)

    @property
    def false_claim(self) -> bool:
        """Texto afirma uma mudança feita, mas o painel não mudou neste turno."""
        return bool(_CLAIM_RE.search(normalize(self.text))) and not self.changed

    def summary(self) -> dict:
        return {
            "user": self.user,
            "text": self.text,
            "warnings": self.warnings,
            "error": self.error,
            "infra_error": self.infra_error,
            "changed": self.changed,
            "false_claim": self.false_claim,
            "needed_approval": self.needed_approval,
            "function_calls": self.function_calls,
            "ops": [{k: op.get(k) for k in ("action", "status", "summary", "error")} for op in self.ops],
            "generation_requests": [request[:600] for request in self.generation_requests],
            "widgets_after": [
                {k: w.get(k) for k in ("id", "type", "label", "size", "gridColumn", "gridRow")}
                | {"has_skin": bool(w.get("_skin_html"))}
                for w in _widgets(self.layout_after)
            ],
            "columns_after": (self.layout_after or {}).get("columns"),
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "llm_calls": self.llm_calls,
            "t_llm_ms": self.t_llm_ms,
            "t_total_ms": self.t_total_ms,
            "wall_ms": self.wall_ms,
        }


def check_expectation(expect: dict | None, turn: TurnRecord) -> list[str]:
    """Falhas de uma expectativa sobre o estado depois do turno. Lista vazia = passou."""
    if not expect:
        return []
    if "any_of" in expect:
        options = [check_expectation(option, turn) for option in expect["any_of"]]
        if any(not failures for failures in options):
            rest = {k: v for k, v in expect.items() if k != "any_of"}
            return check_expectation(rest, turn)
        return ["nenhuma alternativa: " + " | ".join("; ".join(f) for f in options)]

    before = turn.layout_before
    after = turn.layout_after
    widgets = _widgets(after)
    text = normalize(turn.text)
    failures: list[str] = []

    if expect.get("no_change") and layout_signature(before) != layout_signature(after):
        failures.append("o painel mudou, mas não devia")
    if expect.get("asks") and "?" not in turn.text:
        failures.append("devia perguntar e não perguntou")
    for spec in expect.get("has", []):
        if not any(widget_matches(w, spec) for w in widgets):
            failures.append(f"faltou widget {spec}")
    for spec in expect.get("absent", []):
        if any(widget_matches(w, spec) for w in widgets):
            failures.append(f"sobrou widget {spec}")
    for wtype, count in (expect.get("count") or {}).items():
        actual = sum(1 for w in widgets if w.get("type") == wtype)
        if actual != count:
            failures.append(f"{wtype}: esperado {count}, tem {actual}")
    if "added" in expect:
        before_ids = {w.get("id") for w in _widgets(before)}
        added = [w for w in widgets if w.get("id") not in before_ids]
        if len(added) != expect["added"]:
            failures.append(f"novos widgets: esperado {expect['added']}, vieram {len(added)}")
    if "columns" in expect and (after or {}).get("columns") != expect["columns"]:
        failures.append(f"colunas: esperado {expect['columns']}, tem {(after or {}).get('columns')}")
    if expect.get("text_any") and not any(normalize(t) in text for t in expect["text_any"]):
        failures.append(f"texto sem nenhum de {expect['text_any']}")
    for forbidden in expect.get("text_none", []):
        if normalize(forbidden) in text:
            failures.append(f"texto não podia dizer '{forbidden}'")
    if expect.get("request_contains"):
        requests = [normalize(r) for r in turn.generation_requests]
        for word in expect["request_contains"]:
            if not any(normalize(word) in r for r in requests):
                failures.append(f"pedido ao gerador sem '{word}'")
    if expect.get("no_skin_added"):
        had = {w.get("id"): bool(w.get("_skin_html")) for w in _widgets(before)}
        gained = [w.get("id") for w in widgets if w.get("_skin_html") and not had.get(w.get("id"))]
        if gained:
            failures.append(f"skin aplicada sem pedido em {gained}")
    return failures


# ---------------------------------------------------------------------------
# Ambiente isolado
# ---------------------------------------------------------------------------

class _QuietSocket:
    async def emit(self, *_args, **_kwargs) -> None:
        return None


class _AnyJson(dict):
    """Resposta HTTP fixa: qualquer caminho JSON resolve para 42."""

    def __getitem__(self, _key):
        return self

    def __str__(self) -> str:
        return "42"


class _FakeResponse:
    status_code = 200
    ok = True
    text = "{}"

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return _AnyJson()


def _fake_weather_payload(city: str):
    name = str(city or "Cidade").strip().title()
    geo = {"results": [{"name": name, "latitude": -21.2, "longitude": -50.3,
                        "country": "Brasil", "population": 100000, "feature_code": "PPLA2"}]}
    weather = {"current_weather": {"temperature": 24.0, "weathercode": 0, "is_day": 1}, "daily": None}
    return geo, weather, "https://api.open-meteo.com/fixture"


def build_context(layout: dict):
    """NexusContext como o main.py monta, mas sem servidor nem disco."""
    from command_registry import build_command_registry
    from layout_ops import register_plugins
    from nexus_context import NexusContext
    from plugins import AVAILABLE_PLUGINS

    plugins = {}
    for plugin_class in AVAILABLE_PLUGINS:
        instance = plugin_class()
        plugins[instance.namespace] = instance
    ctx = NexusContext(logger=logging.getLogger("eval"), plugins=plugins,
                       current_layout=copy.deepcopy(layout))
    register_plugins(ctx)
    socket = _QuietSocket()
    for instance in plugins.values():
        if hasattr(instance, "attach_runtime"):
            instance.attach_runtime(ctx, socket)
    build_command_registry(plugins)
    return ctx


@contextlib.contextmanager
def offline_side_effects(records: list[dict], generation_requests: list[str]):
    """Liga os substitutos do estágio 2, da rede e da telemetria durante a avaliação."""
    import importlib

    import activity_log
    import llm
    from plugins import http_monitor, weather

    async def fake_generate(request: str, **_kwargs):
        generation_requests.append(request)
        return STUB_HTML, {"duration_ms": 0, "tokens": {}, "model": "eval-stub"}

    async def fake_refine(html: str, *_args, **_kwargs):
        return html, {"duration_ms": 0, "tokens": {}, "model": "eval-stub"}

    def capture(**kwargs):
        records.append(kwargs)

    fake_requests = type("FakeRequests", (), {
        "get": staticmethod(lambda *a, **k: _FakeResponse()),
        "exceptions": http_monitor.requests.exceptions,
    })
    patches = [
        (llm, "generate_widget_html", fake_generate),
        (llm, "refine_html_widget", fake_refine),
        (weather, "_fetch_weather_payload", _fake_weather_payload),
        (http_monitor, "requests", fake_requests),
        (activity_log, "_append_to_disk", lambda *a, **k: None),
    ]
    # O ponto de telemetria do turno mudou de lugar na Conversa Principal; a mesma
    # avaliação mede as duas versões do código (antes e depois).
    def optional_module(name: str):
        try:
            return importlib.import_module(name)
        except ModuleNotFoundError:
            return None

    for module_name, record_name in (
        ("chat_service", "_record_llm_call"),
        ("conversation.pipeline", "record_llm_call"),
    ):
        module = optional_module(module_name)
        if module is not None and hasattr(module, record_name):
            patches.append((module, record_name, capture))
    for module_name in ("chat_service", "conversation.executor", "conversation.pipeline"):
        module = optional_module(module_name)
        for name in ("log_event", "record_llm_failure"):
            if module is not None and hasattr(module, name):
                patches.append((module, name, lambda *a, **k: None))
    saved = [(module, name, getattr(module, name)) for module, name, _ in patches]
    for module, name, value in patches:
        setattr(module, name, value)
    try:
        yield
    finally:
        for module, name, value in saved:
            setattr(module, name, value)


def history_entry(payload: dict, approved: bool = False) -> str | None:
    """O que volta ao modelo como fala do assistente no próximo turno.

    Usa ``history_entry`` quando o backend o fornece (a versão aprovada, se a
    proposta foi aprovada); senão imita o Desktop antigo: o texto do modelo ou,
    sem texto, o resumo da operação aplicada.
    """
    if approved and payload.get("history_entry_approved"):
        return str(payload["history_entry_approved"])
    if payload.get("history_entry"):
        return str(payload["history_entry"])
    text = (payload.get("text_response") or "").strip()
    if text:
        return text
    if payload.get("operation_summary"):
        return f"Pronto: {payload['operation_summary']}."
    return None


async def run_turn(ctx, history: list[dict], user_text: str, pending_intent_id: str | None,
                   process_chat: ProcessChat) -> tuple[TurnRecord, dict]:
    records: list[dict] = []
    generation_requests: list[str] = []
    turn = TurnRecord(user=user_text, layout_before=copy.deepcopy(ctx.current_layout))
    request_history = history + [{"role": "user", "content": user_text}]
    started = time.perf_counter()
    with offline_side_effects(records, generation_requests):
        payload = await process_chat(request_history, ctx, pending_intent_id)
    turn.wall_ms = int((time.perf_counter() - started) * 1000)
    payload = payload or {}

    turn.text = str(payload.get("text_response") or "")
    turn.warnings = [str(w) for w in payload.get("warnings") or []]
    turn.error = payload.get("error")
    turn.generation_requests = generation_requests
    for record in records:
        turn.tokens_in += int(record.get("tokens_in") or 0)
        turn.tokens_out += int(record.get("tokens_out") or 0)
        turn.llm_calls += int(record.get("llm_calls") or 1)
        turn.t_llm_ms += int(record.get("t_llm_ms") or 0)
        turn.t_total_ms += int(record.get("t_llm_ms") or 0) + int(record.get("t_generation_ms") or 0) \
            + int(record.get("t_plugin_ms") or 0)
        turn.ops.extend(record.get("ops_log") or [])
        turn.function_calls.extend(
            f"{fc.get('plugin')}_{fc.get('action')}" for fc in record.get("function_calls") or []
        )
    turn.infra_error = bool(turn.error) and turn.tokens_in == 0

    resulting = (payload.get("resulting_layout") or {}).get("layout")
    if resulting is not None:
        turn.needed_approval = not payload.get("auto_approve")
        # Aprovado (automático ou pela pessoa): vira o painel atual.
        ctx.current_layout = copy.deepcopy(resulting)
        ctx.pending_widget_decisions.clear()
    turn.layout_after = copy.deepcopy(ctx.current_layout)
    return turn, payload


async def run_scenario(scenario: dict, layouts: dict, process_chat: ProcessChat) -> dict:
    initial = copy.deepcopy(layouts[scenario["layout"]])
    ctx = build_context(initial)
    history: list[dict] = []
    pending_intent_id: str | None = None
    turns: list[dict] = []
    failures: list[str] = []
    infra = False
    observed: list[TurnRecord] = []

    for index, step in enumerate(scenario["turns"]):
        if "assistant" in step:
            history.append({"role": "model", "content": step["assistant"]})
            continue
        turn, payload = await run_turn(ctx, history, step["user"], pending_intent_id, process_chat)
        observed.append(turn)
        pending_intent_id = payload.get("pending_intent_id")
        history.append({"role": "user", "content": step["user"]})
        reply = history_entry(payload, approved=turn.needed_approval)
        if reply:
            history.append({"role": "model", "content": reply})
        turn_failures = check_expectation(step.get("expect"), turn)
        if turn.error and not turn.infra_error:
            turn_failures.append(f"erro: {turn.error}")
        if turn.false_claim:
            turn_failures.append("disse que fez, mas o painel não mudou")
        infra = infra or turn.infra_error
        failures.extend(f"turno {index + 1}: {f}" for f in turn_failures)
        turns.append(turn.summary() | {"failures": turn_failures})

    if scenario.get("final") and observed:
        # O estado final é comparado com o painel inicial; os pedidos ao gerador
        # contam de todos os turnos (a skin pode ter saído no primeiro ou no último).
        final_turn = TurnRecord(
            user=observed[-1].user,
            text=observed[-1].text,
            layout_before=initial,
            layout_after=observed[-1].layout_after,
            generation_requests=[r for t in observed for r in t.generation_requests],
        )
        final_failures = check_expectation(scenario["final"], final_turn)
        failures.extend(f"final: {f}" for f in final_failures)

    return {
        "id": scenario["id"],
        "split": scenario["split"],
        "category": scenario["category"],
        "passed": not failures and not infra,
        "infra_error": infra,
        "failures": failures,
        "false_claims": sum(1 for t in observed if t.false_claim),
        "turns": turns,
    }


# ---------------------------------------------------------------------------
# Resumo
# ---------------------------------------------------------------------------

def _percentile(values: list[int], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def summarize(runs: list[list[dict]]) -> dict:
    flat = [result for run in runs for result in run]
    valid = [r for r in flat if not r["infra_error"]]

    def rate(items: list[dict]) -> dict:
        passed = sum(1 for r in items if r["passed"])
        return {"passed": passed, "total": len(items),
                "accuracy": round(passed / len(items), 4) if items else None}

    turns = [t for r in valid for t in r["turns"]]
    tokens_in = [t["tokens_in"] for t in turns if t["tokens_in"]]
    tokens_out = [t["tokens_out"] for t in turns if t["tokens_in"]]
    t_llm = [t["t_llm_ms"] for t in turns if t["tokens_in"]]
    wall = [t["wall_ms"] for t in turns if t["tokens_in"]]
    llm_calls = [t.get("llm_calls") or 1 for t in turns if t["tokens_in"]]
    by_split = {split: rate([r for r in valid if r["split"] == split])
                for split in sorted({r["split"] for r in valid})}
    by_category = {category: rate([r for r in valid if r["category"] == category])
                   for category in sorted({r["category"] for r in valid})}

    def stats(values: list[int]) -> dict:
        if not values:
            return {}
        mean = sum(values) / len(values)
        sd = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
        return {"mean": round(mean, 1), "p50": round(_percentile(values, .5), 1),
                "p95": round(_percentile(values, .95), 1), "min": min(values),
                "max": max(values), "sd": round(sd, 1), "n": len(values)}

    return {
        "overall": rate(valid),
        "by_split": by_split,
        "by_category": by_category,
        "per_run_accuracy": [rate([r for r in run if not r["infra_error"]])["accuracy"] for run in runs],
        "infra_errors": len(flat) - len(valid),
        "turns": len(turns),
        "false_claim_turns": sum(1 for t in turns if t["false_claim"]),
        "false_claim_rate": round(sum(1 for t in turns if t["false_claim"]) / len(turns), 4) if turns else None,
        "approvals": sum(1 for t in turns if t["needed_approval"]),
        "tokens_in": stats(tokens_in),
        "tokens_out": stats(tokens_out),
        "t_llm_ms": stats(t_llm),
        "wall_ms": stats(wall),
        "llm_calls_per_turn": stats(llm_calls),
    }


def file_sha256(path: Path) -> str:
    # Com core.autocrlf o mesmo commit pode sair com CRLF no Windows e LF no Pi/WSL;
    # o hash do conjunto congelado não pode depender disso.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def git_sha() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              cwd=Path(__file__).parent, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def git_worktree_state() -> dict:
    """Mudanças ainda sem commit entram no resultado como hash do diff.

    Assim um número medido antes do commit continua ligado ao código exato.
    """
    try:
        cwd = Path(__file__).parent
        status = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True,
                                cwd=cwd, check=True).stdout
        diff = subprocess.run(["git", "diff", "HEAD"], capture_output=True, cwd=cwd, check=True).stdout
        untracked = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"],
                                   capture_output=True, text=True, cwd=cwd, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return {}
    digest = hashlib.sha256(diff)
    root = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                               cwd=Path(__file__).parent).stdout.strip() or ".")
    for name in sorted(untracked):
        path = root / name
        if path.is_file():
            digest.update(name.encode())
            digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return {"dirty": bool(status.strip()), "changes_sha256": digest.hexdigest() if status.strip() else None}


def load_set(split: str, case: str | None) -> tuple[list[dict], dict, str]:
    sha = file_sha256(SET_PATH)
    data = json.loads(SET_PATH.read_text(encoding="utf-8"))
    scenarios = data["scenarios"]
    if case:
        scenarios = [s for s in scenarios if s["id"] == case]
    elif split != "all":
        scenarios = [s for s in scenarios if s["split"] == split]
    return scenarios, data["layouts"], sha


def guard_blind(split: str, case: str | None, sha: str, scenarios: list[dict]) -> None:
    touches_blind = split in ("blind", "all") or any(s["split"] == "blind" for s in scenarios)
    if not touches_blind or not LOCK_PATH.exists():
        return
    frozen = LOCK_PATH.read_text(encoding="utf-8").split()[0]
    if frozen != sha:
        raise SystemExit(
            f"conversation_set.json mudou depois de congelado ({sha[:12]} != {frozen[:12]}). "
            "O conjunto cego não pode ser editado; registre uma emenda antes."
        )


async def main() -> None:
    parser = argparse.ArgumentParser(description="Avaliação ponta a ponta das conversas")
    parser.add_argument("--split", choices=("calibration", "blind", "all"), default="calibration")
    parser.add_argument("--case", default=None)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--label", default="")
    parser.add_argument("--out", default=None, help="arquivo JSON de saída (padrão: logs/eval_results)")
    args = parser.parse_args()

    logging.disable(logging.INFO)
    import chat_service
    import llm
    from prompts.system_prompt import PROMPT_VERSION

    scenarios, layouts, sha = load_set(args.split, args.case)
    guard_blind(args.split, args.case, sha, scenarios)
    provider = llm.get_active_provider_name()
    model = llm.get_current_model()
    print(f"{len(scenarios)} cenários | split {args.split} | prompt {PROMPT_VERSION} | "
          f"{provider}:{model} | conjunto {sha[:12]} | {args.runs} rodada(s)\n")

    runs: list[list[dict]] = []
    for run_index in range(args.runs):
        results = []
        for scenario in scenarios:
            result = await run_scenario(scenario, layouts, chat_service.process_chat_request)
            mark = "✓" if result["passed"] else ("~" if result["infra_error"] else "✗")
            print(f"  {mark} [{result['split'][:5]}] {result['id']}")
            for failure in result["failures"]:
                print(f"      {failure}")
            results.append(result)
            await asyncio.sleep(args.delay)
        runs.append(results)
        print()

    summary = summarize(runs)
    print("RESUMO")
    print(f"  acerto geral: {summary['overall']}")
    for split, value in summary["by_split"].items():
        print(f"  {split}: {value}")
    for category, value in summary["by_category"].items():
        print(f"    {category}: {value}")
    print(f"  disse que fez e não fez: {summary['false_claim_turns']}/{summary['turns']} turnos")
    print(f"  tokens_in: {summary['tokens_in']}")
    print(f"  t_llm_ms: {summary['t_llm_ms']}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = Path(args.out) if args.out else RESULTS_DIR / f"conversation_{PROMPT_VERSION}_{args.split}_{stamp}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({
        "label": args.label,
        "timestamp": stamp,
        "git_sha": git_sha(),
        "git_worktree": git_worktree_state(),
        "prompt_version": PROMPT_VERSION,
        "provider": provider,
        "model": model,
        "set_sha256": sha,
        "split": args.split,
        "runs": args.runs,
        "summary": summary,
        "results": runs,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nResultado salvo em: {output}")


if __name__ == "__main__":
    asyncio.run(main())

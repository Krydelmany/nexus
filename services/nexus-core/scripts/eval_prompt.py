#!/usr/bin/env python3
"""
eval_prompt.py — Avaliação de regressão do prompt e da orquestração contra o golden set.

Roda cada caso de scripts/golden_set.json contra o LLM real sem executar plugins
nem alterar o layout: uma chamada do orquestrador por caso, com o catálogo
completo de tools. A conversa ponta a ponta (execução, laço de correção, resultado
no painel) é medida por scripts/eval_conversation.py.

Uso:
    python scripts/eval_prompt.py                 # 1 execução completa
    python scripts/eval_prompt.py --runs 3        # 3 execuções (média — temp 0.3 tem variância)
    python scripts/eval_prompt.py --only criacao  # filtra por categoria
    python scripts/eval_prompt.py --case create-timer-com-duracao
    python scripts/eval_prompt.py --delay 6       # espaçamento entre chamadas (rate limit)

Usa o provider ativo (NEXUS_LLM_PROVIDER / NEXUS_LLM_MODEL). Resultados salvos em
logs/eval_results/.

Critério de aprovação por caso:
    expected_tools == []  e sem expected_any_of → passa se NENHUMA tool foi chamada
    expected_tools != []                        → passa se TODAS estão presentes (extras não reprovam)
    expected_any_of presente                    → adicionalmente, pelo menos UMA delas presente
    forbidden_tools presente                    → reprova se QUALQUER uma delas aparecer
    expected_text_any_of presente               → adicionalmente, o texto contém pelo menos UM trecho
"""
import argparse
import asyncio
import copy
import json
import sys
import time
from datetime import datetime
from pathlib import Path

# Garante UTF-8 no terminal Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Permite importar módulos do nexus-core rodando de dentro de scripts/
sys.path.insert(0, str(Path(__file__).parent.parent))

GOLDEN_SET = Path(__file__).parent / "golden_set.json"
RESULTS_DIR = Path(__file__).parent.parent / "logs" / "eval_results"
EVALUATION_MODES = ("raw",)


def load_golden_set(only_category: str | None, only_case: str | None) -> tuple[list[dict], dict]:
    data = json.loads(GOLDEN_SET.read_text(encoding="utf-8"))
    layouts = data.get("layouts", {})
    cases = data.get("cases", [])
    if only_category:
        cases = [c for c in cases if c.get("category") == only_category]
    if only_case:
        cases = [c for c in cases if c.get("id") == only_case]
    if not cases:
        print("[ERRO] Nenhum caso corresponde ao filtro.")
        sys.exit(1)
    return cases, layouts


def check_case(case: dict, returned_tools: list[str], text: str = "") -> bool:
    expected: list[str] = case.get("expected_tools", [])
    any_of: list[str] = case.get("expected_any_of", [])
    forbidden: list[str] = case.get("forbidden_tools", [])
    text_any_of: list[str] = case.get("expected_text_any_of", [])

    if not expected and not any_of:
        tools_ok = len(returned_tools) == 0
    else:
        tools_ok = all(t in returned_tools for t in expected)
        if any_of:
            tools_ok = tools_ok and any(t in returned_tools for t in any_of)
    if forbidden:
        tools_ok = tools_ok and not any(t in returned_tools for t in forbidden)

    if not text_any_of:
        return tools_ok

    normalized_text = text.casefold()
    return tools_ok and any(fragment.casefold() in normalized_text for fragment in text_any_of)


def resolve_case_for_available_tools(case: dict, available_tool_names: set[str]) -> dict:
    """Aplica a expectativa alternativa de casos dependentes da plataforma."""
    required_capability = case.get('requires_available_tool')
    if not required_capability or required_capability in available_tool_names:
        return case
    resolved = copy.deepcopy(case)
    resolved.update(case.get('when_unavailable') or {})
    return resolved


def availability_variant_for_case(case: dict, available_tool_names: set[str]) -> str:
    """Identifica qual expectativa dependente da plataforma foi efetivamente usada."""
    required_capability = case.get('requires_available_tool')
    if not required_capability:
        return 'not_applicable'
    return 'available' if required_capability in available_tool_names else 'unavailable'


async def run_case(
    case: dict,
    layouts: dict,
    available_tool_names: set[str] | None = None,
    *,
    mode: str = "raw",
) -> dict:
    """Avalia um caso numa chamada do orquestrador (uma rodada, sem executar nada).

    As tools de layout do modelo (layout_edit_widget, layout_arrange, layout_undo)
    são comparadas pelas operações internas em que se expandem — o mesmo nome que o
    golden set sempre usou (layout_reorder_widget, layout_apply_skin...). A conversa
    completa, com execução e laço de correção, é medida por eval_conversation.py.
    """
    if mode not in EVALUATION_MODES:
        raise ValueError(f"Modo de avaliação inválido: {mode}")

    from conversation.tools import internal_tool_names
    from llm import get_action_from_history, get_available_tool_names

    tool_inventory = (
        set(available_tool_names)
        if available_tool_names is not None
        else get_available_tool_names()
    )
    effective_case = resolve_case_for_available_tools(case, tool_inventory)
    reproducibility = {
        'available_tool_names': sorted(tool_inventory),
        'availability_variant': availability_variant_for_case(case, tool_inventory),
    }
    if required_capability := case.get('requires_available_tool'):
        reproducibility['requires_available_tool'] = required_capability

    layout_key = effective_case.get("layout")
    layout = layouts.get(layout_key) if layout_key else None

    t0 = time.perf_counter()
    try:
        result = await get_action_from_history(effective_case["history"], current_layout=layout)
    except Exception as exc:
        return {
            "id": case["id"],
            "category": case.get("category", "?"),
            "error": f"{type(exc).__name__}: {exc}",
            "passed": None,
            "mode": mode,
            **reproducibility,
        }

    if result.get('status', 'success') != 'success':
        return {
            "id": case["id"],
            "category": case.get("category", "?"),
            "error": (
                f"falha de API ({result.get('error_reason') or 'erro terminal'}): "
                f"{str(result.get('message') or result.get('text_response') or '')[:100]}"
            ),
            "passed": None,
            "t_llm_ms": result.get('t_llm_ms', 0),
            "model": result.get('model'),
            "fallback_used": bool(result.get('fallback_used')),
            "retry_count": int(result.get('retry_count') or 0),
            "mode": mode,
            **reproducibility,
        }

    model_calls = list(result.get("function_calls") or [])
    model_returned_tools = [call.get('name') or f"{call['plugin']}_{call['action']}" for call in model_calls]
    returned_tools = internal_tool_names(model_calls)
    text = (result.get("text_response") or "").strip()

    # Falha de infraestrutura (503/timeout com retries esgotados): o llm.py devolve um
    # texto-sentinela de erro com tokens_in=0 (nenhuma resposta real da API). Não é
    # erro de roteamento do prompt — não pontua nem a favor nem contra.
    if not model_calls and result.get("tokens_in", 0) == 0:
        return {
            "id": case["id"],
            "category": case.get("category", "?"),
            "error": f"falha de API (retries esgotados): {text[:100]}",
            "passed": None,
            "mode": mode,
            **reproducibility,
        }

    passed = check_case(effective_case, returned_tools, text)

    return {
        "id": case["id"],
        "category": case.get("category", "?"),
        "expected": effective_case.get("expected_tools", []),
        "expected_any_of": effective_case.get("expected_any_of", []),
        "forbidden_tools": effective_case.get("forbidden_tools", []),
        "expected_text_any_of": effective_case.get("expected_text_any_of", []),
        "mode": mode,
        "model_returned": model_returned_tools,
        "returned": returned_tools,
        "passed": passed,
        "tokens_in": result.get("tokens_in", 0),
        "tokens_out": result.get("tokens_out", 0),
        "tools_sent": result.get("tools_sent", []),
        "t_llm_ms": result.get("t_llm_ms", 0),
        "t_wall_ms": int((time.perf_counter() - t0) * 1000),
        "model": result.get("model"),
        "text_preview": text[:150],
        **reproducibility,
    }


def print_run(results: list[dict], mode: str) -> None:
    for r in results:
        if r.get("error"):
            print(f"  🞪 ERRO   {r['id']}: {r['error']}")
            continue
        icon = "✓" if r["passed"] else "✗"
        exp = r["expected"] or (["(qualquer: " + "|".join(r["expected_any_of"]) + ")"] if r["expected_any_of"] else ["(nenhuma)"])
        print(f"  {icon} {r['id']}  esperado={exp} retornado={r['returned'] or ['(nenhuma)']}")
        if r.get("model_returned") != r.get("returned"):
            print(f"      chamadas do modelo={r['model_returned'] or ['(nenhuma)']}")
        if not r["passed"] and r.get("text_preview"):
            print(f"      texto: {r['text_preview']!r}")


def summarize(all_runs: list[list[dict]]) -> dict:
    per_category: dict[str, dict] = {}
    per_run_acc: list[float] = []
    tokens_in_all: list[int] = []
    latency_all: list[int] = []
    tool_counts_all: list[int] = []

    for run in all_runs:
        scored = [r for r in run if r.get("passed") is not None]
        if scored:
            per_run_acc.append(sum(1 for r in scored if r["passed"]) / len(scored))
        for r in scored:
            cat = per_category.setdefault(r["category"], {"passed": 0, "total": 0})
            cat["total"] += 1
            if r["passed"]:
                cat["passed"] += 1
            tokens_in_all.append(r["tokens_in"])
            latency_all.append(r["t_llm_ms"])
            tool_counts_all.append(len(r.get("tools_sent", [])))

    n_errors = sum(1 for run in all_runs for r in run if r.get("passed") is None)
    return {
        "accuracy_mean": sum(per_run_acc) / len(per_run_acc) if per_run_acc else 0.0,
        "accuracy_per_run": per_run_acc,
        "per_category": {
            k: {"accuracy": v["passed"] / v["total"], **v} for k, v in sorted(per_category.items())
        },
        "tokens_in_mean": sum(tokens_in_all) / len(tokens_in_all) if tokens_in_all else 0,
        "tools_sent_mean": sum(tool_counts_all) / len(tool_counts_all) if tool_counts_all else 0,
        "t_llm_ms_mean": sum(latency_all) / len(latency_all) if latency_all else 0,
        "errors": n_errors,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="Avaliação de regressão do system prompt (golden set)")
    parser.add_argument("--runs", type=int, default=1, help="número de execuções completas (padrão: 1)")
    parser.add_argument("--delay", type=float, default=4.0, help="segundos entre chamadas (rate limit; padrão: 4)")
    parser.add_argument("--only", type=str, default=None, help="filtra por categoria (criacao/layout/conversacional/fallback/ambiguo)")
    parser.add_argument("--case", type=str, default=None, help="roda um único caso pelo id")
    parser.add_argument("--model", type=str, default=None, help="modelo Gemini a usar (padrão: o ativo)")
    parser.add_argument(
        "--mode",
        choices=EVALUATION_MODES,
        default="raw",
        help="raw: uma chamada do orquestrador por caso (a conversa completa fica em eval_conversation.py)",
    )
    args = parser.parse_args()

    from prompts.system_prompt import PROMPT_VERSION
    import llm

    if args.model:
        if not llm.set_current_model(args.model):
            print(f"[ERRO] Modelo desconhecido: {args.model}. Disponíveis: {list(llm.get_available_models())}")
            sys.exit(1)

    cases, layouts = load_golden_set(args.only, args.case)
    model = llm.get_current_model()
    available_tool_names = llm.get_available_tool_names()

    modes = (args.mode,)
    print(
        f"Golden set: {len(cases)} casos | prompt v{PROMPT_VERSION} | modelo {model} "
        f"| {len(available_tool_names)} tools disponíveis | {args.runs} execução(ões) "
        f"| modo {args.mode}\n"
    )

    all_runs_by_mode: dict[str, list[list[dict]]] = {mode: [] for mode in modes}
    for run_idx in range(args.runs):
        for mode_index, mode in enumerate(modes):
            print(f"— Execução {run_idx + 1}/{args.runs} | modo {mode} —")
            results: list[dict] = []
            for case_index, case in enumerate(cases):
                results.append(await run_case(
                    case,
                    layouts,
                    available_tool_names,
                    mode=mode,
                ))
                has_next_case = case_index < len(cases) - 1
                has_next_mode = mode_index < len(modes) - 1
                has_next_run = run_idx < args.runs - 1
                if has_next_case or has_next_mode or has_next_run:
                    await asyncio.sleep(args.delay)
            print_run(results, mode)
            all_runs_by_mode[mode].append(results)
            print()

    summaries = {mode: summarize(all_runs_by_mode[mode]) for mode in modes}
    print("═" * 60)
    for mode in modes:
        summary = summaries[mode]
        print(f"RESUMO ({mode}) — prompt v{PROMPT_VERSION} | modelo {model}")
        print(f"  Acerto total (média de {args.runs} run(s)): {summary['accuracy_mean']:.1%}")
        for cat, s in summary["per_category"].items():
            print(f"    {cat:<15} {s['passed']}/{s['total']}  ({s['accuracy']:.0%})")
        print(f"  tokens_in médio: {summary['tokens_in_mean']:.0f}")
        print(f"  tools por chamada: {summary['tools_sent_mean']:.1f}")
        print(f"  t_llm médio:     {summary['t_llm_ms_mean']:.0f}ms")
        if summary["errors"]:
            print(f"  ⚠ casos com erro de API (não pontuados): {summary['errors']}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_file = RESULTS_DIR / f"eval_{PROMPT_VERSION}_{args.mode}_{ts}.json"
    single_mode = len(modes) == 1
    out_file.write_text(
        json.dumps(
            {
                "prompt_version": PROMPT_VERSION,
                "model": model,
                "runs": args.runs,
                "timestamp": ts,
                "mode": args.mode,
                "available_tool_names": sorted(available_tool_names),
                "summary": summaries[modes[0]] if single_mode else summaries,
                "results": all_runs_by_mode[modes[0]] if single_mode else all_runs_by_mode,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nResultado salvo em: {out_file}")


if __name__ == "__main__":
    asyncio.run(main())

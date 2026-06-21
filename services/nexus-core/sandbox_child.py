"""
Nexus Core — Sandbox Child Process

Executado como subprocesso ISOLADO por ast_sandbox.execute_generate_isolated().
Lê um JSON {"code": "..."} do stdin, valida + executa generate() no sandbox
(AST + RestrictedPython) e escreve UMA linha JSON no stdout com o resultado.

Por que um processo separado?
  asyncio.wait_for / asyncio.to_thread NÃO conseguem interromper código
  CPU-bound (ex.: `for i in range(10**12): pass`). Uma thread não pode ser
  morta; um processo do SO pode (terminate/kill), liberando o núcleo de CPU.
  Esta é a "Camada 2" descrita na monografia: subprocesso + timeout que mata
  loops infinitos de verdade.

Protocolo (stdin -> stdout, ambos JSON em UTF-8, uma linha):
  entrada:  {"code": "<source da função generate()>"}
  sucesso:  {"status": "ok", "result": {...}}
  inseguro: {"status": "unsafe", "violations": ["..."]}
  erro:     {"status": "error", "message": "..."}

Nunca escreve nada além da linha JSON final em stdout — prints do usuário são
capturados pelo PrintCollector do RestrictedPython, não vazam para cá.
"""
import json
import sys


def _limit_memory_mb(mb: int = 256) -> None:
    """
    Limita o address space do subprocesso (defesa contra exaustão de memória —
    ex: `"x" * 10**9`, que estoura a RAM em milissegundos, ANTES do timeout de 3s
    conseguir matar). O SO mata o processo ao exceder, protegendo o Pi.

    `resource` é Unix-only (cgroups/rlimit do Linux). No Windows (dev) é no-op —
    o isolamento real de memória vale no alvo de deploy (Raspberry Pi/Linux).
    """
    if sys.platform == 'win32':
        return
    try:
        import resource
        limit = mb * 1024 * 1024
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        new_hard = hard if (hard != resource.RLIM_INFINITY and hard < limit) else limit
        resource.setrlimit(resource.RLIMIT_AS, (limit, new_hard))
    except Exception:
        # Nunca derruba o filho por causa do limite — o timeout + AST seguem valendo.
        pass


def _emit(obj: dict) -> None:
    # default=str: valores não serializáveis (datetime, Decimal) viram string
    # em vez de quebrar a fronteira entre processos. Se ainda assim a serialização
    # falhar (ex.: __str__ do objeto lança), emite um erro estruturado em vez de
    # morrer com traceback — o pai veria stdout vazio e daria erro genérico.
    try:
        payload = json.dumps(obj, default=str)
    except (TypeError, ValueError) as exc:
        payload = json.dumps({"status": "error", "message": f"resultado não serializável: {exc}"[:200]})
    sys.stdout.write(payload)
    sys.stdout.flush()


def main() -> None:
    _limit_memory_mb()  # teto de memória antes de qualquer execução do código do usuário
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
        code = payload["code"]
    except (ValueError, KeyError, TypeError) as exc:
        _emit({"status": "error", "message": f"entrada inválida: {exc}"})
        return

    # Import tardio: mantém o startup do processo mínimo e transforma uma falha
    # de import em erro estruturado em vez de traceback no stderr.
    try:
        from ast_sandbox import validate, execute_generate
    except Exception as exc:  # pragma: no cover - ambiente quebrado
        _emit({"status": "error", "message": f"falha ao importar sandbox: {exc}"})
        return

    analysis = validate(code)
    if not analysis["safe"]:
        _emit({"status": "unsafe", "violations": analysis["violations"]})
        return

    try:
        result = execute_generate(analysis["compiled_code"], analysis["restricted_globals"])
    except Exception as exc:
        _emit({"status": "error", "message": str(exc)[:200]})
        return

    _emit({"status": "ok", "result": result})


if __name__ == "__main__":
    main()

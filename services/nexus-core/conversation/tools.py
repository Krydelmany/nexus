"""Tools de layout que o modelo vê e a tradução para as operações internas.

O modelo recebe três tools de layout no lugar das nove antigas. Assim o catálogo
inteiro (13 de plugins + 3 de layout) cabe no teto de 16 do OpenCode Go e vai
completo em todo turno — o modelo nunca fica sem a ferramenta certa.

A execução não muda: cada chamada é expandida nas operações que
``layout_ops.apply_layout_operation`` já conhece (``reorder_widget``,
``apply_skin``...), na ordem segura. A classificação de risco e a validação
continuam vendo as mesmas operações de antes.
"""

from __future__ import annotations

from typing import Any

from layout_grid import SIZE_DIMENSIONS


_SIZES = ", ".join(f"'{name}'" for name in SIZE_DIMENSIONS)

EDIT_WIDGET = "layout_edit_widget"
ARRANGE = "layout_arrange"
UNDO = "layout_undo"

LAYOUT_TOOLS: list[dict[str, Any]] = [
    {
        "name": EDIT_WIDGET,
        "description": (
            "Muda UM cartão que já está no painel (ou o recém-criado neste turno, com "
            "widget_id '__last_added__'). Preencha só o que muda: nome, tamanho, posição, "
            "cidade do clima, tema visual (skin) ou o conteúdo de um cartão personalizado. "
            "Um tema visual (skin) não ocupa espaço: funciona mesmo com o painel cheio."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "widget_id": {
                    "type": "STRING",
                    "description": "O 'id' do cartão no layout atual, ou '__last_added__'.",
                },
                "label": {"type": "STRING", "description": "Novo nome do cartão."},
                "size": {
                    "type": "STRING",
                    "description": f"Novo tamanho (preset): {_SIZES}.",
                },
                "gridColumn": {"type": "INTEGER", "description": "Coluna de destino (começa em 0)."},
                "gridRow": {"type": "INTEGER", "description": "Linha de destino (começa em 0)."},
                "city": {"type": "STRING", "description": "Nova cidade de um cartão de clima."},
                "skin_brief": {
                    "type": "STRING",
                    "description": (
                        "Tema visual para media_player, system_monitor ou button_grid. Descreva o "
                        "tema completo (referência, cores, clima visual) — o gerador não vê a "
                        "conversa. Texto vazio '' remove o tema e volta ao visual padrão."
                    ),
                },
                "change_brief": {
                    "type": "STRING",
                    "description": (
                        "Só para cartões personalizados (tipo 'html'): o que mudar no conteúdo, "
                        "interação ou visual, e o que manter. Seja específico."
                    ),
                },
                "patch": {
                    "type": "ARRAY",
                    "items": {"type": "OBJECT"},
                    "description": (
                        "Ajuste fino de campos nativos em JSON Patch, ex.: "
                        "[{\"op\":\"add\",\"path\":\"/display_fields\",\"value\":[\"ram\"]}] (monitor só com RAM) "
                        "ou botão novo num deck: [{\"op\":\"add\",\"path\":\"/buttons/-\",\"value\":"
                        "{\"label\":\"...\",\"action\":{\"command\":\"...\",\"args\":{}}}}]."
                    ),
                },
            },
            "required": ["widget_id"],
        },
    },
    {
        "name": ARRANGE,
        "description": (
            "Organiza o painel: remove cartões, troca dois cartões de lugar ou muda o número "
            "de colunas. Para substituir um cartão por outro, remova aqui e crie o novo na "
            "mesma resposta."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "remove": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "Ids dos cartões a remover.",
                },
                "swap": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "Dois ids que trocam de lugar.",
                },
                "columns": {"type": "INTEGER", "description": "Número de colunas: 2, 3 ou 4."},
            },
            "required": [],
        },
    },
    {
        "name": UNDO,
        "description": "Desfaz as últimas mudanças do painel (steps=1 desfaz a última).",
        "parameters": {
            "type": "OBJECT",
            "properties": {"steps": {"type": "INTEGER", "description": "Quantas mudanças desfazer (1 a 20)."}},
            "required": [],
        },
    },
]

LAYOUT_TOOL_ACTIONS = {
    EDIT_WIDGET: ("layout", "edit_widget"),
    ARRANGE: ("layout", "arrange"),
    UNDO: ("layout", "undo"),
}


def _op(action: str, args: dict[str, Any], origin: int | None) -> dict[str, Any]:
    call = {"plugin": "layout", "action": action, "args": args}
    if origin is not None:
        call["_origin"] = origin
    return call


def _edit_widget_ops(args: dict[str, Any], origin: int | None) -> list[dict[str, Any]]:
    widget_id = args.get("widget_id")
    ops: list[dict[str, Any]] = []
    patch = [item for item in (args.get("patch") or []) if isinstance(item, dict)]
    label = args.get("label")
    change_brief = (args.get("change_brief") or "").strip()

    if change_brief:
        html_args: dict[str, Any] = {"widget_id": widget_id, "change_brief": change_brief}
        if label:
            html_args["label"] = label
        if args.get("size"):
            html_args["size"] = args["size"]
        ops.append(_op("update_html_widget", html_args, origin))
    elif label:
        patch = [{"op": "replace", "path": "/label", "value": label}, *patch]
    if patch:
        ops.append(_op("update_widget", {"widget_id": widget_id, "patch": patch}, origin))

    geometry = {key: args[key] for key in ("size", "gridColumn", "gridRow") if args.get(key) is not None}
    if geometry:
        ops.append(_op("reorder_widget", {"widget_id": widget_id, **geometry}, origin))
    if "skin_brief" in args and args["skin_brief"] is not None:
        ops.append(_op("apply_skin", {"widget_id": widget_id, "skin_brief": str(args["skin_brief"])}, origin))
    if args.get("city"):
        # Por último: a troca de cidade recria o cartão com outro id.
        city_args: dict[str, Any] = {"widget_id": widget_id, "new_city": args["city"]}
        if label:
            city_args["label"] = label
        ops.append(_op("change_weather_city", city_args, origin))
    return ops


def _arrange_ops(args: dict[str, Any], origin: int | None) -> list[dict[str, Any]]:
    ops = [
        _op("remove_widget", {"widget_id": str(widget_id)}, origin)
        for widget_id in (args.get("remove") or [])
        if widget_id
    ]
    if args.get("columns"):
        ops.append(_op("change_columns", {"columns": args["columns"]}, origin))
    swap = [str(widget_id) for widget_id in (args.get("swap") or []) if widget_id]
    if len(swap) == 2:
        ops.append(_op("swap_widgets", {"widget_id_a": swap[0], "widget_id_b": swap[1]}, origin))
    return ops


def expand_calls(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Troca as tools de layout do modelo pelas operações internas.

    Cada operação leva ``_origin`` (índice da chamada do modelo) para o resultado
    voltar à chamada certa. Chamadas de plugins passam como estão.
    """
    expanded: list[dict[str, Any]] = []
    for index, call in enumerate(calls):
        action = call.get("action")
        args = call.get("args") or {}
        if call.get("plugin") == "layout" and action == "edit_widget":
            expanded.extend(_edit_widget_ops(args, index))
        elif call.get("plugin") == "layout" and action == "arrange":
            expanded.extend(_arrange_ops(args, index))
        elif call.get("plugin") == "layout" and action == "undo":
            expanded.append(_op("rollback", {"steps": args.get("steps") or 1}, index))
        else:
            expanded.append({**call, "_origin": index})
    return expanded


def internal_tool_names(calls: list[dict[str, Any]]) -> list[str]:
    """Nomes 'plugin_action' das operações internas (golden set e telemetria)."""
    return [f"{call.get('plugin')}_{call.get('action')}" for call in expand_calls(calls)]

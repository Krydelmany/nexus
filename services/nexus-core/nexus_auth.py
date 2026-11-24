"""
Nexus Core — Autenticação leve (token de estação/operador ou compartilhado) + origens CORS.

Design retrocompatível e fail-closed:
  - Sem NEXUS_OPERATOR_TOKENS e sem NEXUS_API_TOKEN → modo dev local ("local-dev").
  - NEXUS_API_TOKEN (legado) → token único compartilhado, resolvido como "shared-token".
  - NEXUS_OPERATOR_TOKENS="giovani:tok1,gabriel:tok2" → tokens individuais nomeados,
    resolvendo o operator_id autenticado para auditoria de aprovações HITL.
    Configuração malformada (sem ':', vazio, ID reservado ou duplicado) falha fechado
    com ValueError na carga.
  - Todas as comparações de token usam ``hmac.compare_digest`` em bytes UTF-8
    (cabeçalhos não-ASCII retornam 401, nunca 500).

Escopo honesto no Desktop:
  No app Desktop (``apps/desktop/src/config.ts``), ``VITE_NEXUS_TOKEN`` é definido no
  build/ambiente da instalação. Portanto, o ``operator_id`` registrado em aprovações
  vindas do Desktop identifica a instalação/estação configurada com aquele token, e
  não um login interativo por sessão/pessoa.
"""
from __future__ import annotations

import hmac
import os
from typing import Any

from fastapi import Header, HTTPException

from logger import setup_logger

logger = setup_logger()

RESERVED_OPERATOR_IDS = frozenset({'shared-token', 'local-dev', 'unknown-operator'})


def _const_eq(left: str, right: str) -> bool:
    """Comparação em tempo constante em bytes UTF-8; surrogates inválidos retornam False."""
    try:
        left_bytes = left.encode('utf-8')
        right_bytes = right.encode('utf-8')
    except UnicodeEncodeError:
        return False
    return hmac.compare_digest(left_bytes, right_bytes)


def extract_auth_token(auth: Any) -> str | None:
    """Extrai o token de handshake Socket.IO apenas se auth for dict e token str UTF-8 válida."""
    if not isinstance(auth, dict):
        return None
    token = auth.get('token')
    if not isinstance(token, str) or not token:
        return None
    try:
        token.encode('utf-8')
    except UnicodeEncodeError:
        return None
    return token


def parse_operator_tokens(raw: str | None) -> dict[str, str]:
    """Parseia ``operador:token,outro:token`` com validação estrita (fail-closed) sem expor segredos."""
    if raw is None or not raw.strip():
        return {}
    tokens: dict[str, str] = {}
    seen_tokens: set[str] = set()
    for idx, part in enumerate(raw.split(','), start=1):
        item = part.strip()
        if not item:
            raise ValueError(f'NEXUS_OPERATOR_TOKENS malformado: entrada #{idx} vazia.')
        if ':' not in item:
            raise ValueError(
                f"NEXUS_OPERATOR_TOKENS malformado: entrada #{idx} sem separador ':' (esperado 'operador:token')."
            )
        operator_id, token = item.split(':', 1)
        operator_id = operator_id.strip()
        token = token.strip()
        if not operator_id or not token:
            raise ValueError(
                f'NEXUS_OPERATOR_TOKENS malformado: entrada #{idx} com operador ou token vazio.'
            )
        if operator_id in RESERVED_OPERATOR_IDS:
            raise ValueError(
                f'NEXUS_OPERATOR_TOKENS inválido: entrada #{idx} usa identificador reservado.'
            )
        if operator_id in tokens:
            raise ValueError(
                f'NEXUS_OPERATOR_TOKENS inválido: entrada #{idx} repete identificador de operador.'
            )
        if token in seen_tokens:
            raise ValueError(
                f'NEXUS_OPERATOR_TOKENS inválido: entrada #{idx} repete token já atribuído.'
            )
        tokens[operator_id] = token
        seen_tokens.add(token)
    return tokens


def _load_env_tokens() -> tuple[str, dict[str, str], bool]:
    api_token = (os.getenv('NEXUS_API_TOKEN') or '').strip()
    operator_tokens = parse_operator_tokens(os.getenv('NEXUS_OPERATOR_TOKENS'))
    if api_token and any(_const_eq(api_token, tok) for tok in operator_tokens.values()):
        raise ValueError(
            'NEXUS_OPERATOR_TOKENS inválido: token de operador colide com NEXUS_API_TOKEN.'
        )
    enforced = bool(api_token or operator_tokens)
    return api_token, operator_tokens, enforced


API_TOKEN, OPERATOR_TOKENS, ENFORCED = _load_env_tokens()

# Origens de dev na mesma máquina (device 5173, desktop 5174).
_DEFAULT_ORIGINS = [
    'http://localhost:5173', 'http://localhost:5174',
    'http://127.0.0.1:5173', 'http://127.0.0.1:5174',
]


def reload_auth_config() -> None:
    """Re-lê variáveis de ambiente com validação estrita (fail-closed)."""
    global API_TOKEN, OPERATOR_TOKENS, ENFORCED
    API_TOKEN, OPERATOR_TOKENS, ENFORCED = _load_env_tokens()


def allowed_origins():
    """
    Origens permitidas no CORS / Socket.IO.
      - NEXUS_ALLOWED_ORIGINS='*'          → libera tudo (NÃO recomendado).
      - NEXUS_ALLOWED_ORIGINS='a,b,c'      → lista explícita (ex: incluir o IP do Pi).
      - vazio                              → localhost dev (default seguro).
    """
    raw = (os.getenv('NEXUS_ALLOWED_ORIGINS') or '').strip()
    if raw == '*':
        return '*'
    if raw:
        return [o.strip() for o in raw.split(',') if o.strip()]
    return list(_DEFAULT_ORIGINS)


def is_auth_enforced() -> bool:
    """True quando token legado ou tokens nomeados de operador estão ativos."""
    return bool(ENFORCED or OPERATOR_TOKENS)


def resolve_operator(provided: Any) -> str | None:
    """
    Resolve o operator_id autenticado usando comparação em tempo constante (UTF-8).

    Retorna:
      - "local-dev" quando a autenticação está desligada;
      - nome do operador quando bate com NEXUS_OPERATOR_TOKENS;
      - "shared-token" quando bate com NEXUS_API_TOKEN legado;
      - None quando a autenticação está ativa e o token é ausente ou inválido.
    """
    if not is_auth_enforced():
        return 'local-dev'
    if not isinstance(provided, str) or not provided:
        return None
    try:
        provided.encode('utf-8')
    except UnicodeEncodeError:
        return None

    matched_operator: str | None = None
    for operator_id, expected_token in OPERATOR_TOKENS.items():
        if expected_token and _const_eq(provided, expected_token):
            if matched_operator is None:
                matched_operator = operator_id

    if matched_operator is not None:
        return matched_operator

    if API_TOKEN and _const_eq(provided, API_TOKEN):
        return 'shared-token'

    return None


def token_ok(provided: Any) -> bool:
    """True se a auth está desligada OU o token fornecido bate com algum token configurado."""
    return resolve_operator(provided) is not None


def default_operator_id() -> str:
    """Fallback para chamadas diretas fora do pipeline HTTP (ex.: testes unitários)."""
    return 'local-dev' if not is_auth_enforced() else 'unknown-operator'


def normalize_operator(value: Any) -> str:
    """Normaliza o parâmetro operator_id para FastAPI Depends e chamadas diretas em testes."""
    if isinstance(value, str) and value.strip():
        return value.strip()
    return default_operator_id()


async def get_current_operator(
    x_nexus_token: str | None = Header(default=None, alias='X-Nexus-Token'),
) -> str:
    """Dependency da FastAPI que retorna o operator_id autenticado (ou 401)."""
    operator_id = resolve_operator(x_nexus_token)
    if operator_id is None:
        raise HTTPException(status_code=401, detail='Token inválido ou ausente.')
    return operator_id


async def require_token(
    x_nexus_token: str | None = Header(default=None, alias='X-Nexus-Token'),
) -> str:
    """Dependency global da FastAPI (aplicada em FastAPI(dependencies=[...]))."""
    return await get_current_operator(x_nexus_token)


if OPERATOR_TOKENS:
    logger.info(
        'Auth: NEXUS_OPERATOR_TOKENS definido (%d operador(es)) — API e Socket.IO exigem token.',
        len(OPERATOR_TOKENS),
    )
elif ENFORCED:
    logger.info('Auth: NEXUS_API_TOKEN definido — API e Socket.IO exigem token.')
else:
    logger.warning(
        'Auth: NEXUS_API_TOKEN/NEXUS_OPERATOR_TOKENS NÃO definido — API/Socket SEM autenticação. '
        'Em rede (Pi/LAN), defina NEXUS_OPERATOR_TOKENS ou NEXUS_API_TOKEN no backend e VITE_NEXUS_TOKEN nos apps.'
    )

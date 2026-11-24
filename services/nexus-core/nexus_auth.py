"""
Nexus Core — Autenticação leve (token individual de operador ou compartilhado) + origens CORS.

Design retrocompatível:
  - Sem NEXUS_OPERATOR_TOKENS e sem NEXUS_API_TOKEN → modo dev local ("local-dev"), sem bloqueio.
  - NEXUS_API_TOKEN (legado) → token único compartilhado, resolvido como "shared-token".
  - NEXUS_OPERATOR_TOKENS="giovani:tok1,gabriel:tok2" → tokens individuais nomeados,
    resolvendo o operator_id autenticado para auditoria de aprovações HITL.
  - Todas as comparações de token usam hmac.compare_digest.
"""
from __future__ import annotations

from contextvars import ContextVar
import hmac
import os
from typing import Any

from fastapi import Header, HTTPException

from logger import setup_logger

logger = setup_logger()


def parse_operator_tokens(raw: str | None) -> dict[str, str]:
    """Parse ``operador:token,outro:token`` into ``{operator_id: token}``."""
    tokens: dict[str, str] = {}
    if not raw:
        return tokens
    for entry in raw.split(','):
        item = entry.strip()
        if not item or ':' not in item:
            continue
        operator_id, token = item.split(':', 1)
        operator_id = operator_id.strip()
        token = token.strip()
        if operator_id and token:
            tokens[operator_id] = token
    return tokens


API_TOKEN = (os.getenv('NEXUS_API_TOKEN') or '').strip()
OPERATOR_TOKENS = parse_operator_tokens(os.getenv('NEXUS_OPERATOR_TOKENS'))
ENFORCED = bool(API_TOKEN or OPERATOR_TOKENS)

_current_operator: ContextVar[str | None] = ContextVar('nexus_current_operator', default=None)

# Origens de dev na mesma máquina (device 5173, desktop 5174).
_DEFAULT_ORIGINS = [
    'http://localhost:5173', 'http://localhost:5174',
    'http://127.0.0.1:5173', 'http://127.0.0.1:5174',
]


def reload_auth_config() -> None:
    """Re-read auth settings from environment variables (primarily for tests)."""
    global API_TOKEN, OPERATOR_TOKENS, ENFORCED
    API_TOKEN = (os.getenv('NEXUS_API_TOKEN') or '').strip()
    OPERATOR_TOKENS = parse_operator_tokens(os.getenv('NEXUS_OPERATOR_TOKENS'))
    ENFORCED = bool(API_TOKEN or OPERATOR_TOKENS)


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
    """True when either legacy shared token or named operator tokens are active."""
    return bool(ENFORCED or OPERATOR_TOKENS)


def resolve_operator(provided: Any) -> str | None:
    """
    Resolve the authenticated operator_id using constant-time comparisons.

    Returns:
      - "local-dev" when authentication is disabled;
      - named operator_id when token matches NEXUS_OPERATOR_TOKENS;
      - "shared-token" when token matches legacy NEXUS_API_TOKEN;
      - None when authentication is enabled and the token is missing/invalid.
    """
    if not is_auth_enforced():
        return 'local-dev'
    if not isinstance(provided, str) or not provided:
        return None

    matched_operator: str | None = None
    for operator_id, expected_token in OPERATOR_TOKENS.items():
        if expected_token and hmac.compare_digest(provided, expected_token):
            if matched_operator is None:
                matched_operator = operator_id

    if matched_operator is not None:
        return matched_operator

    if API_TOKEN and hmac.compare_digest(provided, API_TOKEN):
        return 'shared-token'

    return None


def token_ok(provided: Any) -> bool:
    """True se a auth está desligada OU o token fornecido bate com algum token configurado."""
    return resolve_operator(provided) is not None


def default_operator_id() -> str:
    """Fallback operator identifier outside HTTP requests (e.g. direct unit calls)."""
    return 'local-dev' if not is_auth_enforced() else 'unknown-operator'


def current_operator_id() -> str:
    """Return the operator_id bound to the active request context, if any."""
    return _current_operator.get() or default_operator_id()


def normalize_operator(value: Any) -> str:
    """Resolve an endpoint operator_id argument safely for both FastAPI DI and direct unit calls."""
    if isinstance(value, str) and value.strip():
        return value.strip()
    return current_operator_id()


async def get_current_operator(
    x_nexus_token: str | None = Header(default=None, alias='X-Nexus-Token'),
) -> str:
    """FastAPI dependency returning the authenticated operator_id (or raising 401)."""
    operator_id = resolve_operator(x_nexus_token)
    if operator_id is None:
        raise HTTPException(status_code=401, detail='Token inválido ou ausente.')
    return operator_id


async def require_token(
    x_nexus_token: str | None = Header(default=None, alias='X-Nexus-Token'),
):
    """
    Dependency global da FastAPI (aplicada a todas as rotas via FastAPI(dependencies=[...])).
    Valida o token e disponibiliza o operator_id autenticado no contexto da requisição.
    """
    operator_id = resolve_operator(x_nexus_token)
    if operator_id is None:
        raise HTTPException(status_code=401, detail='Token inválido ou ausente.')
    token = _current_operator.set(operator_id)
    try:
        yield operator_id
    finally:
        _current_operator.reset(token)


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

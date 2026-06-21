"""
Nexus Core — Autenticação leve (token compartilhado) + origens CORS.

Fecha o buraco REAL do projeto: a API/Socket.IO escutavam em 0.0.0.0 com CORS '*'
e SEM autenticação — qualquer dispositivo na rede (ou um site aberto no navegador
via CSRF/DNS-rebinding) podia dirigir o painel, queimar a cota do Gemini e submeter
código ao sandbox. O sandbox tranca a EXECUÇÃO; faltava trancar a PORTA.

Design: token OFF por padrão (sem NEXUS_API_TOKEN no .env → sem checagem, o dev
local continua funcionando). Para proteger em rede (Pi/LAN), defina NEXUS_API_TOKEN
no backend e o MESMO valor como VITE_NEXUS_TOKEN nos apps.
"""
import os

from fastapi import Header, HTTPException

from logger import setup_logger

logger = setup_logger()

API_TOKEN = (os.getenv('NEXUS_API_TOKEN') or '').strip()
ENFORCED = bool(API_TOKEN)

# Origens de dev na mesma máquina (device 5173, desktop 5174).
_DEFAULT_ORIGINS = [
    'http://localhost:5173', 'http://localhost:5174',
    'http://127.0.0.1:5173', 'http://127.0.0.1:5174',
]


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


def token_ok(provided) -> bool:
    """True se a auth está desligada OU o token fornecido bate com o configurado."""
    if not ENFORCED:
        return True
    return bool(provided) and provided == API_TOKEN


async def require_token(x_nexus_token: str | None = Header(default=None, alias='X-Nexus-Token')):
    """
    Dependency global da FastAPI (aplicada a todas as rotas via FastAPI(dependencies=[...])).
    Quando a auth está desligada, sempre passa — zero impacto no dev local.
    O preflight CORS (OPTIONS) é respondido pelo CORSMiddleware antes das dependencies,
    então não é bloqueado aqui.
    """
    if not token_ok(x_nexus_token):
        raise HTTPException(status_code=401, detail='Token inválido ou ausente.')


if ENFORCED:
    logger.info('Auth: NEXUS_API_TOKEN definido — API e Socket.IO exigem token.')
else:
    logger.warning(
        'Auth: NEXUS_API_TOKEN NÃO definido — API/Socket SEM autenticação. '
        'Em rede (Pi/LAN), defina NEXUS_API_TOKEN no backend e VITE_NEXUS_TOKEN nos apps.'
    )

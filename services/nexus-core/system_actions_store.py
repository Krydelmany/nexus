"""
Nexus Core — Config das ações de sistema (Tier 2: capacidades reais curadas).

Lê as seções "webhooks" e "macros" de system_actions.json (gitignored — curadoria
LOCAL do usuário; ver system_actions.json.example). A seção "apps" do mesmo arquivo
é lida por app_discovery.py.

Modelo de segurança: o LLM/botão só referencia entradas que EXISTEM aqui — nomes,
nunca URLs ou comandos crus. Sem entrada na whitelist, a ação não existe.

Formato:
  {
    "webhooks": {
      "luz-sala": { "label": "Luz da sala", "url": "http://...", "method": "POST",
                     "payload": { ... } }
    },
    "macros": {
      "modo-foco": { "label": "Modo foco", "steps": [
        { "command": "media.play_pause" },
        { "command": "system.set_profile", "args": { "profile": "ana-pro" } }
      ]}
    }
  }
"""
import json
import os

_CONFIG_FILE = os.path.join(os.path.dirname(__file__), 'system_actions.json')


def _load_config() -> dict:
    """Lê o JSON de config. Ausente/corrompido → {} (features desligadas, sem crash)."""
    try:
        with open(_CONFIG_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (json.JSONDecodeError, OSError):
        return {}


def _normalize_entries(raw: dict | None, required_key: str) -> dict[str, dict]:
    """Mantém só entradas dict com o campo essencial presente; garante 'label'."""
    out: dict[str, dict] = {}
    for name, entry in (raw or {}).items():
        if not isinstance(entry, dict) or not entry.get(required_key):
            continue
        normalized = dict(entry)
        normalized.setdefault('label', name)
        out[str(name)] = normalized
    return out


def get_webhooks() -> dict[str, dict]:
    """{nome -> {label, url, method?, payload?}} — lido do disco a cada chamada
    (config pequena; edição manual reflete sem reiniciar o backend)."""
    return _normalize_entries(_load_config().get('webhooks'), 'url')


def get_macros() -> dict[str, dict]:
    """{nome -> {label, steps: [{command, args?}]}}"""
    macros = _normalize_entries(_load_config().get('macros'), 'steps')
    # steps precisa ser lista de dicts com 'command'
    return {
        name: m for name, m in macros.items()
        if isinstance(m.get('steps'), list)
        and all(isinstance(s, dict) and s.get('command') for s in m['steps'])
    }

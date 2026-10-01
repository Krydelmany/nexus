"""
User Profile Store — persistência atômica de perfis de usuário.

Mantém a lista de perfis disponíveis e qual está ativo. O perfil ativo é
injetado no system prompt do Gemini para gerar widgets adaptados ao usuário
(faixa etária, necessidades visuais, familiaridade técnica, estilo).

Padrão de escrita atômica espelha layout_store.py: .tmp + os.replace + .bak.
Funções de mutação retornam o state novo (estilo imutável) — facilita testes.
"""

import copy
import json
import os
import shutil
from datetime import date
from typing import Any, Optional

from logger import setup_logger

logger = setup_logger()

PROFILE_FILE = os.path.join(os.path.dirname(__file__), "user_profile.json")
PROFILE_BACKUP = PROFILE_FILE + ".bak"

SCHEMA_VERSION = 1
DEFAULT_PROFILE_ID = "default"


# ---------------------------------------------------------------------------
# Seeds — perfis pré-populados para demo do TCC
# ---------------------------------------------------------------------------

_SEED_PROFILES: list[dict[str, Any]] = [
    {
        "id": "default",
        "first_name": "Padrão",
        "last_name": "",
        "age_range": "adult",
        "visual_needs": "standard",
        "tech_familiarity": "medium",
        "interaction_style": "balanced",
        "context": "uso geral",
        "notes": "",
    },
    {
        "id": "maria-75",
        "first_name": "Maria",
        "last_name": "Souza",
        "age_range": "elderly",
        "visual_needs": "low_vision",
        "tech_familiarity": "low",
        "interaction_style": "minimal",
        "context": "uso doméstico na cozinha",
        "notes": (
            "Usa o device na cozinha, quer ver horário, temperatura e botão "
            "para chamar a filha. Tem catarata — precisa de fontes grandes "
            "e alto contraste. Não conhece termos técnicos."
        ),
    },
    {
        "id": "joao-8",
        "first_name": "João",
        "last_name": "Pereira",
        "age_range": "child",
        "visual_needs": "standard",
        "tech_familiarity": "low",
        "interaction_style": "playful",
        "context": "sala de aula de ciências",
        "notes": (
            "Usa em sala de aula de ciências, gosta de experimentos. "
            "Reage melhor a cores vibrantes, emojis e linguagem lúdica."
        ),
    },
    {
        "id": "ana-pro",
        "first_name": "Ana",
        "last_name": "Lima",
        "age_range": "adult",
        "visual_needs": "standard",
        "tech_familiarity": "high",
        "interaction_style": "minimal",
        "context": "monitoramento de serviços em produção",
        "notes": (
            "Desenvolvedora, monitora serviços em produção. Prefere "
            "interfaces densas, monocromáticas, com tipografia mono em números."
        ),
    },
    # 3º contraste do eixo de adaptação (north-star §4): fecha o gradiente entre
    # denso (ana-pro) e gigante (maria-75) — casual não-técnico, meio do caminho.
    {
        "id": "carlos-casual",
        "first_name": "Carlos",
        "last_name": "Mendes",
        "age_range": "adult",
        "visual_needs": "standard",
        "tech_familiarity": "low",
        "interaction_style": "balanced",
        "context": "home office, trabalho administrativo não-técnico",
        "notes": (
            "Trabalha em home office com tarefas administrativas. Não conhece "
            "jargão técnico — prefere linguagem simples e direta, botões grandes "
            "e fáceis de acertar, poucos widgets por vez e nada de siglas (CPU, "
            "RAM) sem explicação."
        ),
    },
]

# Bump quando NOVOS seeds forem adicionados à lista acima: instalações existentes
# recebem só os seeds inéditos (nunca ressuscita perfil que o usuário apagou depois
# da versão registrada no state).
SEED_VERSION = 2


# ---------------------------------------------------------------------------
# Validação leve
# ---------------------------------------------------------------------------

_VALID_AGE = {"child", "teen", "adult", "elderly"}
_VALID_VISUAL = {"standard", "low_vision", "high_contrast"}
_VALID_TECH = {"low", "medium", "high"}
_VALID_STYLE = {"playful", "balanced", "minimal"}

_NEUTRAL_VALUES = {
    "age_range": "adult",
    "visual_needs": "standard",
    "tech_familiarity": "medium",
    "interaction_style": "balanced",
}


def _split_legacy_name(name: str) -> tuple[str, str]:
    """
    Divide um 'name' legado em (primeiro nome, sobrenome). Seeds antigos usavam
    descritores após a vírgula ("Maria, 75 anos") — isso não é sobrenome. Sem
    vírgula, os tokens seguintes viram sobrenome ("Giovani Claro" → "Claro").
    """
    base = name.split(",")[0].strip()
    parts = base.split()
    if not parts:
        return "", ""
    return parts[0], " ".join(parts[1:])


def age_from_birthdate(birthdate: str) -> Optional[int]:
    """Idade em anos completos hoje; None se a data não for ISO válida/passada."""
    try:
        born = date.fromisoformat(birthdate)
    except (TypeError, ValueError):
        return None
    today = date.today()
    if born > today:
        return None
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def age_range_from_birthdate(birthdate: str) -> Optional[str]:
    """
    Faixa etária derivada da data de nascimento — fonte de verdade quando existe,
    para a faixa não envelhecer junto com o perfil.
    """
    age = age_from_birthdate(birthdate)
    if age is None:
        return None
    if age < 13:
        return "child"
    if age < 18:
        return "teen"
    if age < 60:
        return "adult"
    return "elderly"


def _normalize_profile(profile: dict) -> dict:
    """
    Garante chaves obrigatórias e descarta valores inválidos. Não muta a entrada.

    first_name/last_name são a fonte de verdade do nome; 'name' é sempre
    recomposto a partir deles (compatibilidade com device, chat e prompt).
    """
    p = dict(profile)
    p.setdefault("id", "")

    first = (p.get("first_name") or "").strip()
    last = (p.get("last_name") or "").strip()
    if not first:
        first, legacy_last = _split_legacy_name((p.get("name") or "").strip())
        last = last or legacy_last
    p["first_name"] = first
    p["last_name"] = last
    p["name"] = f"{first} {last}".strip() or "Sem nome"

    birthdate = (p.get("birthdate") or "").strip()
    p["birthdate"] = birthdate if age_from_birthdate(birthdate) is not None else ""
    p["age_range"] = age_range_from_birthdate(p["birthdate"]) or (
        p.get("age_range") if p.get("age_range") in _VALID_AGE else "adult"
    )

    p["visual_needs"] = p.get("visual_needs") if p.get("visual_needs") in _VALID_VISUAL else "standard"
    p["tech_familiarity"] = p.get("tech_familiarity") if p.get("tech_familiarity") in _VALID_TECH else "medium"
    p["interaction_style"] = p.get("interaction_style") if p.get("interaction_style") in _VALID_STYLE else "balanced"
    p["context"] = (p.get("context") or "").strip()
    p["notes"] = (p.get("notes") or "").strip()
    return p


def is_neutral_profile(profile: Optional[dict]) -> bool:
    """
    True se o perfil é "neutro" (todas categorias no default + sem notes/context).
    Quando True, build_user_profile_context() retorna string vazia para não inflar
    o prompt à toa quando o usuário não personalizou nada.
    """
    if not profile:
        return True
    for key, neutral in _NEUTRAL_VALUES.items():
        if profile.get(key) != neutral:
            return False
    if (profile.get("notes") or "").strip():
        return False
    if (profile.get("context") or "").strip() not in ("", "uso geral"):
        return False
    return True


# ---------------------------------------------------------------------------
# Persistência
# ---------------------------------------------------------------------------

def _default_state() -> dict:
    return {
        "version": SCHEMA_VERSION,
        "seed_version": SEED_VERSION,
        "active_profile_id": DEFAULT_PROFILE_ID,
        "profiles": [copy.deepcopy(p) for p in _SEED_PROFILES],
    }


def _migrate_new_seeds(state: dict) -> tuple[dict, bool]:
    """
    Injeta seeds ADICIONADOS depois que este state foi criado (seed_version antiga).
    Só adiciona ids que não existem — deleções feitas pelo usuário após o bump são
    respeitadas porque o seed_version registrado impede reprocessar os mesmos seeds.
    Retorna (state, changed).
    """
    current = state.get("seed_version", 1)
    if current >= SEED_VERSION:
        return state, False
    existing_ids = {p.get("id") for p in state.get("profiles", [])}
    new_seeds = [copy.deepcopy(p) for p in _SEED_PROFILES if p["id"] not in existing_ids]
    if new_seeds:
        logger.info(f"Migrando seeds de perfis: +{[p['id'] for p in new_seeds]}")
    state = {**state, "seed_version": SEED_VERSION,
             "profiles": state.get("profiles", []) + new_seeds}
    return state, True


def _load_from_file(filepath: str) -> Optional[dict]:
    if not os.path.exists(filepath):
        return None
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            logger.error('user_profile.json inválido em %s: não é objeto', filepath)
            return None
        if "profiles" not in data or not isinstance(data["profiles"], list):
            logger.error("user_profile.json inválido em %s: falta 'profiles'", filepath)
            return None
        # Normaliza cada perfil para garantir chaves esperadas
        data["profiles"] = [_normalize_profile(p) for p in data["profiles"]]
        data.setdefault("version", SCHEMA_VERSION)
        data.setdefault("active_profile_id", DEFAULT_PROFILE_ID)
        # Se o ativo não existe mais, força default
        ids = {p["id"] for p in data["profiles"]}
        if data["active_profile_id"] not in ids:
            data["active_profile_id"] = DEFAULT_PROFILE_ID if DEFAULT_PROFILE_ID in ids else (
                data["profiles"][0]["id"] if data["profiles"] else DEFAULT_PROFILE_ID
            )
        return data
    except json.JSONDecodeError as e:
        logger.error('user_profile.json corrompido em %s: %s', filepath, e)
        return None
    except Exception as e:
        logger.exception('Erro lendo %s', filepath)
        return None


def load_profile_state() -> dict:
    """
    Carrega o state do disco. Se não existir nem backup, cria o state padrão
    com seeds e persiste imediatamente — primeira execução já vem com 4 perfis
    de demo prontos para o TCC.
    """
    state = _load_from_file(PROFILE_FILE)
    if state is None:
        logger.warning("user_profile.json ausente/corrompido — tentando backup")
        state = _load_from_file(PROFILE_BACKUP)
        if state is not None:
            logger.info("Estado de perfis recuperado do backup")
            save_profile_state(state)

    if state is None:
        logger.info("Inicializando user_profile.json com seeds de demo")
        state = _default_state()
        save_profile_state(state)
        return state

    # Instalação existente: injeta apenas seeds novos (ver _migrate_new_seeds)
    state, changed = _migrate_new_seeds(state)
    if changed:
        save_profile_state(state)
    return state


def save_profile_state(state: dict) -> bool:
    """Escreve o state em disco de forma atômica (.tmp + replace) com backup."""
    if not isinstance(state, dict) or "profiles" not in state:
        logger.error("Tentativa de salvar state inválido — ignorando")
        return False
    try:
        if os.path.exists(PROFILE_FILE):
            shutil.copy2(PROFILE_FILE, PROFILE_BACKUP)

        tmp = PROFILE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
        os.replace(tmp, PROFILE_FILE)

        logger.info(
            f"user_profile salvo ({len(state['profiles'])} perfis, "
            f"ativo={state.get('active_profile_id')})"
        )
        return True
    except Exception as e:
        logger.exception('Erro salvando user_profile')
        return False


# ---------------------------------------------------------------------------
# API pública (mutações imutáveis)
# ---------------------------------------------------------------------------

def get_active_profile(state: Optional[dict]) -> Optional[dict]:
    if not state:
        return None
    active_id = state.get("active_profile_id")
    for p in state.get("profiles", []):
        if p.get("id") == active_id:
            return p
    return None


def get_profile(state: dict, profile_id: str) -> Optional[dict]:
    for p in state.get("profiles", []):
        if p.get("id") == profile_id:
            return p
    return None


def upsert_profile(state: dict, profile: dict) -> dict:
    """
    Cria ou atualiza um perfil. Se profile['id'] já existe → substitui;
    caso contrário → adiciona ao final. Retorna o state novo.
    """
    new_state = copy.deepcopy(state)
    normalized = _normalize_profile(profile)
    if not normalized.get("id"):
        raise ValueError("Perfil sem 'id'")
    if not normalized.get("first_name"):
        raise ValueError("Perfil sem 'first_name'")

    profiles = new_state.get("profiles", [])
    for i, existing in enumerate(profiles):
        if existing.get("id") == normalized["id"]:
            profiles[i] = normalized
            new_state["profiles"] = profiles
            return new_state

    profiles.append(normalized)
    new_state["profiles"] = profiles
    return new_state


def delete_profile(state: dict, profile_id: str) -> dict:
    """
    Remove um perfil. Bloqueia remoção do perfil ativo (UI deve trocar antes)
    e do perfil 'default' (sentinel garantido).
    """
    if profile_id == DEFAULT_PROFILE_ID:
        raise ValueError("Não é permitido remover o perfil 'default'")
    if state.get("active_profile_id") == profile_id:
        raise ValueError("Troque o perfil ativo antes de remover este")

    new_state = copy.deepcopy(state)
    new_state["profiles"] = [p for p in new_state.get("profiles", []) if p.get("id") != profile_id]
    return new_state


def set_active(state: dict, profile_id: str) -> dict:
    """Troca o perfil ativo. Levanta ValueError se o ID não existir."""
    if not get_profile(state, profile_id):
        raise ValueError(f"Perfil '{profile_id}' não encontrado")
    new_state = copy.deepcopy(state)
    new_state["active_profile_id"] = profile_id
    return new_state

"""
Skin library — saves and retrieves HTML skins for media_player and system_monitor widgets.
"""
import json
import os
import uuid
from datetime import datetime, timezone

_SKINS_FILE = os.path.join(os.path.dirname(__file__), "skins.json")


def _load_raw() -> list[dict]:
    if not os.path.exists(_SKINS_FILE):
        return []
    try:
        with open(_SKINS_FILE, "r", encoding="utf-8") as f:
            return json.load(f).get("skins", [])
    except Exception:
        return []


def _write(skins: list[dict]) -> None:
    with open(_SKINS_FILE, "w", encoding="utf-8") as f:
        json.dump({"version": "1.0", "skins": skins}, f, ensure_ascii=False, indent=2)


def list_skins(widget_type: str | None = None) -> list[dict]:
    """Returns all skins (without html body) optionally filtered by widget_type.
    Includes html_length for fingerprint matching on the frontend."""
    skins = _load_raw()
    if widget_type:
        skins = [s for s in skins if s.get("widget_type") == widget_type]
    return [
        {**{k: v for k, v in s.items() if k != "html"}, "html_length": len(s.get("html", ""))}
        for s in skins
    ]


def save_skin(name: str, widget_type: str, html: str, description: str | None = None) -> dict:
    """Saves a new skin entry. Returns the metadata (without html).
    `description` captures the user prompt that originated the skin (when available)."""
    skins = _load_raw()
    entry = {
        "id": f"skin_{uuid.uuid4().hex[:8]}",
        "name": name,
        "widget_type": widget_type,
        "html": html,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if description:
        entry["description"] = description
    skins.append(entry)
    _write(skins)
    return {k: v for k, v in entry.items() if k != "html"}


def find_matching_skin(widget_type: str, html: str) -> dict | None:
    """Returns metadata for a skin with the exact same type and HTML."""
    for skin in _load_raw():
        if skin.get("widget_type") == widget_type and skin.get("html") == html:
            return {k: v for k, v in skin.items() if k != "html"}
    return None


def save_skin_once(
    name: str,
    widget_type: str,
    html: str,
    description: str | None = None,
) -> tuple[dict, bool]:
    """Saves a skin only when its exact content is not already in the library.

    Returns ``(metadata, created)`` so API callers can distinguish a new entry
    from an existing identical skin.
    """
    existing = find_matching_skin(widget_type, html)
    if existing:
        return existing, False
    return save_skin(name, widget_type, html, description), True


def upsert_skin(
    name: str,
    widget_type: str,
    html: str,
    description: str | None = None,
) -> tuple[dict, str]:
    """Creates or updates the skin identified by (name, widget_type).

    Used to ship reference skins with the code: running the seed again refreshes
    their HTML in place instead of piling up duplicates. The skin id is stable, so
    widgets that already use it keep matching it in the library.

    Returns ``(metadata, outcome)`` where outcome is "created", "updated" or "unchanged".
    """
    skins = _load_raw()
    for skin in skins:
        if skin.get("name") == name and skin.get("widget_type") == widget_type:
            if skin.get("html") == html and skin.get("description") == description:
                return {k: v for k, v in skin.items() if k != "html"}, "unchanged"
            skin["html"] = html
            if description:
                skin["description"] = description
            skin["updated_at"] = datetime.now(timezone.utc).isoformat()
            _write(skins)
            return {k: v for k, v in skin.items() if k != "html"}, "updated"
    return save_skin(name, widget_type, html, description), "created"


def get_skin(skin_id: str) -> dict | None:
    """Returns the full skin including html, or None if not found."""
    for s in _load_raw():
        if s["id"] == skin_id:
            return s
    return None


def delete_skin(skin_id: str) -> bool:
    """Deletes a skin by ID. Returns True if deleted."""
    skins = _load_raw()
    new_skins = [s for s in skins if s["id"] != skin_id]
    if len(new_skins) == len(skins):
        return False
    _write(new_skins)
    return True

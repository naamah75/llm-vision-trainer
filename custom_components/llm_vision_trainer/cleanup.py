"""Pure cleanup planning helpers (kept dependency-free for deterministic tests)."""
from __future__ import annotations
from pathlib import Path
import re
from typing import Any

NON_CARRIER_KEYS = {"non corriere", "not a courier", "not courier"}

def normalize_label(description: str) -> str:
    value = re.sub(r"\s+", " ", str(description).strip().casefold())
    value = re.sub(r"^(?:corriere|courier)\s+", "", value)
    return re.sub(r"[^a-z0-9à-ÿ]+", " ", value).strip()

def retention_indexes(paths: list[Any], descriptions: list[Any], keep: int) -> list[int]:
    if not 1 <= keep <= 100:
        raise ValueError("Limite non valido")
    groups: dict[str, list[tuple[float, int]]] = {}
    for index, (path, text) in enumerate(zip(paths, descriptions)):
        carrier = normalize_label(str(text))
        if not carrier or carrier in NON_CARRIER_KEYS:
            continue
        try: modified = Path(str(path)).stat().st_mtime
        except OSError: modified = float(index)
        groups.setdefault(carrier, []).append((modified, index))
    remove: list[int] = []
    for values in groups.values():
        values.sort(reverse=True)
        remove.extend(index for _, index in values[keep:])
    return sorted(remove)

def non_carrier_indexes(descriptions: list[Any]) -> list[int]:
    return [i for i, text in enumerate(descriptions) if normalize_label(str(text)) in NON_CARRIER_KEYS]

def classification_cleanup_ids(records: dict[str, dict[str, Any]], action: str,
                               keep: int | None = None) -> list[str]:
    """Plan classified-history removal without Home Assistant dependencies."""
    if action == "non_carrier":
        return sorted(event_id for event_id, item in records.items()
                      if str(item.get("label", "")).casefold() == "non_corriere")
    if action != "retention" or keep is None or not 1 <= keep <= 100:
        raise ValueError("Pulizia o limite non valido")
    groups: dict[str, list[tuple[str, str]]] = {}
    for event_id, item in records.items():
        label = str(item.get("label", "")).strip().casefold()
        if not label or label == "non_corriere":
            continue
        when = str(item.get("updated_at") or item.get("classified_at") or "")
        groups.setdefault(label, []).append((when, event_id))
    remove: list[str] = []
    for values in groups.values():
        values.sort(reverse=True)
        remove.extend(event_id for _, event_id in values[keep:])
    return sorted(remove)

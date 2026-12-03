from __future__ import annotations
import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import shutil
from typing import Any
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from .const import STORE_KEY, STORE_VERSION
from .cleanup import classification_cleanup_ids
from .models import Classification, utcnow

EMPTY = {"schema": STORE_VERSION, "candidates": {}, "classifications": {}, "dismissed": {}, "migration": {}}

class TrainerStore:
    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store(hass, STORE_VERSION, STORE_KEY)
        self._lock = asyncio.Lock()
        self._data: dict[str, Any] | None = None
        self._hass = hass

    async def _load_locked(self) -> dict[str, Any]:
        if self._data is None:
            raw = await self._store.async_load() or {}
            self._data = deepcopy(EMPTY)
            for key in EMPTY:
                if isinstance(raw.get(key), dict): self._data[key].update(raw[key])
        return self._data

    async def snapshot(self) -> dict[str, Any]:
        async with self._lock: return deepcopy(await self._load_locked())

    async def candidate_for(self, event_id: str) -> dict[str, Any] | None:
        """Return a candidate without changing queue/classification state."""
        async with self._lock:
            data = await self._load_locked()
            candidate = data["candidates"].get(event_id)
            if candidate is None:
                candidate = (data["classifications"].get(event_id) or {}).get("candidate")
            return deepcopy(candidate) if candidate else None

    async def upsert_candidates(self, items: list[dict[str, Any]]) -> None:
        async with self._lock:
            data = await self._load_locked()
            for item in items:
                event_id = str(item.get("event_id", ""))
                if event_id and event_id not in data["classifications"] and event_id not in data["dismissed"]: data["candidates"][event_id] = item
            await self._store.async_save(data)

    async def classify(self, event_id: str, label: str) -> dict[str, Any] | None:
        async with self._lock:
            data = await self._load_locked(); candidate = data["candidates"].pop(event_id, None)
            old = data["classifications"].get(event_id)
            if candidate is None and old: candidate = old.get("candidate", {})
            if candidate is None: return None
            record = Classification(event_id, label, updated_at=utcnow(), candidate=candidate,
                                    classified_at=(old or {}).get("classified_at", utcnow()), migrated=bool((old or {}).get("migrated"))).as_dict()
            data["classifications"][event_id] = record; await self._store.async_save(data); return deepcopy(record)

    async def remove_classification(self, event_id: str, requeue: bool = True) -> bool:
        async with self._lock:
            data = await self._load_locked(); record = data["classifications"].pop(event_id, None)
            if not record: return False
            candidate = record.get("candidate") or {}
            if requeue and candidate.get("event_id") and candidate.get("image_id"): data["candidates"][event_id] = candidate
            await self._store.async_save(data); return True

    async def import_legacy(self, labels: dict[str, Any]) -> int:
        async with self._lock:
            data = await self._load_locked()
            if data["migration"].get("ring_training_v1"): return 0
            count = 0
            for event_id, label in labels.items():
                event_id, label = str(event_id), str(label)
                if event_id and label and event_id not in data["classifications"]:
                    data["classifications"][event_id] = Classification(event_id, label, candidate={"event_id": event_id, "source": "ring_training"}, migrated=True).as_dict(); count += 1
            data["migration"]["ring_training_v1"] = {"completed_at": utcnow(), "imported": count}
            await self._store.async_save(data); return count

    @staticmethod
    def _purge_token(data: dict[str, Any]) -> str:
        return hashlib.sha256(json.dumps(data.get("candidates", {}), sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    async def preview_candidate_purge(self) -> dict[str, Any]:
        async with self._lock:
            data = await self._load_locked(); items = list(data["candidates"].values())
            referenced = {str(x.get("candidate", {}).get("image_id") or "") for x in data["classifications"].values()}
            cache_count = len({str(x.get("image_id") or "") for x in items if x.get("image_id")} - referenced)
            return {"status": "preview", "count": len(items),
                    "counts": {"memory": 0, "history": 0, "candidates": len(items), "cache": cache_count},
                    "items": [{"event_id": x.get("event_id"), "title": x.get("title"), "image_id": x.get("image_id")} for x in items[:100]],
                    "truncated": len(items) > 100, "confirm_token": self._purge_token(data)}

    async def apply_candidate_purge(self, token: str, image_root: Path) -> dict[str, Any]:
        async with self._lock:
            data = await self._load_locked()
            if not token or not hmac.compare_digest(token, self._purge_token(data)):
                raise ValueError("Anteprima scaduta: la coda è cambiata; eseguire una nuova anteprima")
            original = deepcopy(data); candidates = list(data["candidates"].values())
            referenced = {str(x.get("candidate", {}).get("image_id") or "") for x in data["classifications"].values()}
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            storage = Path(self._hass.config.path(".storage"))
            backup = storage / "llm_vision_trainer" / "backups" / f"{stamp}-candidate-purge.json"
            quarantine = storage / "llm_vision_trainer" / "candidate_quarantine" / stamp
            moved: list[tuple[Path, Path]] = []
            def prepare():
                backup.parent.mkdir(parents=True, exist_ok=True)
                temp = backup.with_suffix(".tmp")
                temp.write_text(json.dumps(original, ensure_ascii=False, indent=2), encoding="utf-8"); os.replace(temp, backup)
                quarantine.mkdir(parents=True, exist_ok=True)
                for item in candidates:
                    image_id = str(item.get("image_id") or "")
                    source = image_root / image_id
                    if image_id and image_id not in referenced and Path(image_id).name == image_id and source.is_file():
                        target = quarantine / image_id; shutil.move(str(source), str(target)); moved.append((target, source))
            try:
                await self._hass.async_add_executor_job(prepare)
            except Exception:
                await self._hass.async_add_executor_job(self._restore_moved, moved)
                raise
            data["candidates"] = {}
            dismissed_at = datetime.now(timezone.utc).isoformat()
            for item in candidates:
                event_id = str(item.get("event_id") or "")
                if event_id: data["dismissed"][event_id] = {"dismissed_at": dismissed_at}
            try: await self._store.async_save(data)
            except Exception:
                data.clear(); data.update(original)
                def restore():
                    for source, target in reversed(moved):
                        target.parent.mkdir(parents=True, exist_ok=True); shutil.move(str(source), str(target))
                await self._hass.async_add_executor_job(restore); raise
            return {"status": "ok", "removed": len(candidates), "images_quarantined": len(moved),
                    "backup": str(backup), "quarantine": str(quarantine)}

    @staticmethod
    def _history_plan(data: dict[str, Any], action: str, keep: int | None) -> list[str]:
        return classification_cleanup_ids(data.get("classifications", {}), action, keep)

    @classmethod
    def _history_token(cls, data: dict[str, Any], action: str, keep: int | None,
                       event_ids: list[str]) -> str:
        payload = {"candidates": data.get("candidates", {}),
                   "classifications": data.get("classifications", {}),
                   "action": action, "keep": keep, "event_ids": event_ids}
        return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    async def preview_history_cleanup(self, action: str, keep: int | None = None,
                                      protected_images: set[str] | None = None) -> dict[str, Any]:
        async with self._lock:
            data = await self._load_locked()
            event_ids = self._history_plan(data, action, keep)
            items = [data["classifications"][event_id] for event_id in event_ids]
            removed_images = {str(x.get("candidate", {}).get("image_id") or "") for x in items}
            referenced = {str(x.get("image_id") or "") for x in data["candidates"].values()}
            referenced.update(str(x.get("candidate", {}).get("image_id") or "")
                              for event_id, x in data["classifications"].items() if event_id not in event_ids)
            referenced.update(protected_images or set())
            cache_ids = sorted(x for x in removed_images if x and x not in referenced and Path(x).name == x)
            return {"status": "preview", "count": len(event_ids), "cache_count": len(cache_ids),
                    "items": [{"event_id": x.get("event_id"), "title": x.get("candidate", {}).get("title"),
                               "label": x.get("label"), "image_id": x.get("candidate", {}).get("image_id")}
                              for x in items[:100]], "truncated": len(items) > 100,
                    "confirm_token": self._history_token(data, action, keep, event_ids)}

    async def apply_history_cleanup(self, action: str, keep: int | None, token: str,
                                    image_root: Path, protected_images: set[str] | None = None) -> dict[str, Any]:
        """Remove classified history and quarantine only cache files with no remaining owner."""
        async with self._lock:
            data = await self._load_locked(); event_ids = self._history_plan(data, action, keep)
            if not token or not hmac.compare_digest(token, self._history_token(data, action, keep, event_ids)):
                raise ValueError("Anteprima scaduta: lo storico è cambiato; eseguire una nuova anteprima")
            original = deepcopy(data); removed = [data["classifications"][x] for x in event_ids]
            for event_id in event_ids: data["classifications"].pop(event_id, None)
            referenced = {str(x.get("image_id") or "") for x in data["candidates"].values()}
            referenced.update(str(x.get("candidate", {}).get("image_id") or "") for x in data["classifications"].values())
            referenced.update(protected_images or set())
            image_ids = sorted({str(x.get("candidate", {}).get("image_id") or "") for x in removed} - referenced)
            image_ids = [x for x in image_ids if x and Path(x).name == x]
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            storage = Path(self._hass.config.path(".storage"))
            backup = storage / "llm_vision_trainer" / "backups" / f"{stamp}-history-{action}.json"
            quarantine = storage / "llm_vision_trainer" / "history_quarantine" / stamp
            moved: list[tuple[Path, Path]] = []
            def prepare():
                backup.parent.mkdir(parents=True, exist_ok=True)
                temp = backup.with_suffix(".tmp")
                temp.write_text(json.dumps(original, ensure_ascii=False, indent=2), encoding="utf-8")
                os.replace(temp, backup); quarantine.mkdir(parents=True, exist_ok=True)
                for image_id in image_ids:
                    source = image_root / image_id
                    if source.is_file():
                        target = quarantine / image_id; shutil.move(str(source), str(target)); moved.append((target, source))
            try:
                await self._hass.async_add_executor_job(prepare)
            except Exception:
                data.clear(); data.update(original)
                await self._hass.async_add_executor_job(self._restore_moved, moved)
                raise
            try: await self._store.async_save(data)
            except Exception:
                data.clear(); data.update(original)
                await self._hass.async_add_executor_job(self._restore_moved, moved); raise
            return {"status": "ok", "removed": len(event_ids), "images_quarantined": len(moved),
                    "backup": str(backup), "quarantine": str(quarantine),
                    "_rollback": {"original": original, "moved": moved}}

    @staticmethod
    def _restore_moved(moved: list[tuple[Path, Path]]) -> None:
        for source, target in reversed(moved):
            if source.exists():
                target.parent.mkdir(parents=True, exist_ok=True); shutil.move(str(source), str(target))

    async def rollback_history_cleanup(self, receipt: dict[str, Any]) -> None:
        rollback = receipt.get("_rollback") or {}
        async with self._lock:
            data = await self._load_locked(); data.clear(); data.update(deepcopy(rollback["original"]))
            await self._store.async_save(data)
            await self._hass.async_add_executor_job(self._restore_moved, rollback.get("moved", []))

"""Единый каталог runtime-данных для web-приложения и Telegram-бота.

Приоритет пути:
1. ``GENPOST_DATA_DIR``
2. ``RAILWAY_VOLUME_MOUNT_PATH`` (Railway выставляет сам, если к сервису
   примонтирован Volume)
3. корень репозитория — то же локальное поведение, что и раньше
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from app.config import BASE_DIR

STATE_FILENAME = "genpost_bot_state.json"
RUNTIME_FILENAME = "genpost_bot_runtime.json"
LOCK_FILENAME = "genpost_bot.lock"
ANALYTICS_FILENAME = "genpost_bot_analytics.json"
IMAGES_DIRNAME = "generated_images"

RUNTIME_FILENAMES = (STATE_FILENAME, RUNTIME_FILENAME, ANALYTICS_FILENAME)


def resolve_data_dir(project_root: Path | None = None) -> Path:
    """Каталог, куда пишутся все runtime-файлы. Создаётся при отсутствии."""
    root = (project_root or BASE_DIR).resolve()
    raw = (os.getenv("GENPOST_DATA_DIR") or "").strip()
    if not raw:
        raw = (os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or "").strip()

    if raw:
        path = Path(raw).expanduser()
        path = path if path.is_absolute() else (root / path)
    else:
        path = root

    path = path.resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def state_path(data_dir: Path | None = None) -> Path:
    return (data_dir or resolve_data_dir()) / STATE_FILENAME


def runtime_path(data_dir: Path | None = None) -> Path:
    return (data_dir or resolve_data_dir()) / RUNTIME_FILENAME


def lock_path(data_dir: Path | None = None) -> Path:
    return (data_dir or resolve_data_dir()) / LOCK_FILENAME


def analytics_path(data_dir: Path | None = None) -> Path:
    return (data_dir or resolve_data_dir()) / ANALYTICS_FILENAME


def images_dir(data_dir: Path | None = None) -> Path:
    return (data_dir or resolve_data_dir()) / IMAGES_DIRNAME


def _artifact_present(directory: Path, name: str) -> bool:
    path = directory / name
    if name == IMAGES_DIRNAME:
        return path.is_dir() and any(path.iterdir())
    return path.is_file()


def _has_runtime_artifacts(directory: Path) -> bool:
    return any(_artifact_present(directory, name) for name in (*RUNTIME_FILENAMES, IMAGES_DIRNAME))


def migrate_legacy_runtime_files(
    data_dir: Path | None = None,
    project_root: Path | None = None,
) -> list[str]:
    """Одноразово копирует старые файлы в data dir, не перезаписывая уже существующие.

    Источники: корень репозитория (web + ``genpost_bot.py``) и ``app/``
    (устаревшая копия бота).
    """
    root = (project_root or BASE_DIR).resolve()
    dest = (data_dir or resolve_data_dir(project_root=root)).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    copied: list[str] = []
    names = (*RUNTIME_FILENAMES, IMAGES_DIRNAME)
    dest_empty = not _has_runtime_artifacts(dest)

    for source in (root, root / "app"):
        source = source.resolve()
        if source == dest or not source.is_dir() or not _has_runtime_artifacts(source):
            continue
        # В новый пустой каталог копируем всё, что есть. Если data dir —
        # корень репозитория, дополнительно подтягиваем недостающие файлы из app/.
        if not dest_empty and dest != root:
            continue
        for name in names:
            src = source / name
            dst = dest / name
            if dst.exists() or not src.exists():
                continue
            if src.is_dir():
                if not any(src.iterdir()):
                    continue
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
            copied.append(str(src))
    return copied


def ensure_runtime_data(project_root: Path | None = None) -> Path:
    """Создаёт data dir, переносит legacy-файлы, готовит каталог картинок."""
    data_dir = resolve_data_dir(project_root=project_root)
    migrate_legacy_runtime_files(data_dir=data_dir, project_root=project_root)
    images_dir(data_dir).mkdir(parents=True, exist_ok=True)
    return data_dir


def empty_analytics() -> dict:
    return {"events": [], "subscriptions": {}, "payment_events": []}


def load_analytics(path: Path | None = None) -> dict:
    target = path or analytics_path()
    if not target.exists():
        return empty_analytics()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return empty_analytics()
    if not isinstance(data, dict):
        return empty_analytics()
    events = data.get("events")
    subscriptions = data.get("subscriptions")
    payment_events = data.get("payment_events")
    return {
        "events": events if isinstance(events, list) else [],
        "subscriptions": subscriptions if isinstance(subscriptions, dict) else {},
        "payment_events": payment_events if isinstance(payment_events, list) else [],
    }


def save_analytics(payload: dict, path: Path | None = None) -> None:
    target = path or analytics_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    normalized = {
        "events": list(payload.get("events", []))[-5000:],
        "subscriptions": payload.get("subscriptions", {})
        if isinstance(payload.get("subscriptions"), dict)
        else {},
        "payment_events": list(payload.get("payment_events", []))[-2000:],
    }
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(target)

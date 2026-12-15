import base64
import uuid
from pathlib import Path

import requests

from app.config import BASE_DIR
from app.runtime_data import IMAGES_DIRNAME, ensure_runtime_data, images_dir, resolve_data_dir

LOCAL_IMAGE_PREFIX = "local://"
_MAX_STORED_IMAGES = 200


def __getattr__(name: str):
    if name == "GENERATED_IMAGES_DIR":
        return generated_images_dir()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def generated_images_dir() -> Path:
    return images_dir()


def _cleanup_old_images() -> None:
    directory = generated_images_dir()
    if not directory.exists():
        return
    files = sorted(
        directory.glob("*"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for stale_file in files[_MAX_STORED_IMAGES:]:
        try:
            stale_file.unlink(missing_ok=True)
        except OSError:
            pass


def save_image_bytes(image_bytes: bytes, suffix: str = ".png") -> str:
    ensure_runtime_data()
    directory = generated_images_dir()
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{suffix}"
    path = directory / filename
    path.write_bytes(image_bytes)
    _cleanup_old_images()
    return f"{LOCAL_IMAGE_PREFIX}{IMAGES_DIRNAME}/{filename}"


def save_image_from_data_uri(data_uri: str) -> str:
    _, encoded = data_uri.split(",", 1)
    return save_image_bytes(base64.b64decode(encoded))


def is_remote_image_url(image_ref: str) -> bool:
    lowered = (image_ref or "").strip().lower()
    return lowered.startswith("http://") or lowered.startswith("https://")


def should_upload_image_as_file(image_ref: str) -> bool:
    return bool((image_ref or "").strip()) and not is_remote_image_url(image_ref)


def _safe_relative(ref_tail: str) -> Path | None:
    rel = Path(ref_tail)
    if rel.is_absolute() or any(part == ".." for part in rel.parts):
        return None
    return rel


def resolve_local_image_path(image_ref: str) -> Path | None:
    ref = (image_ref or "").strip()
    if not ref.startswith(LOCAL_IMAGE_PREFIX):
        return None
    rel = _safe_relative(ref[len(LOCAL_IMAGE_PREFIX) :])
    if rel is None:
        return None

    data_candidate = resolve_data_dir() / rel
    if data_candidate.is_file():
        return data_candidate

    legacy = BASE_DIR / rel
    if legacy.is_file():
        return legacy
    return data_candidate


def load_image_bytes(image_ref: str) -> bytes:
    ref = (image_ref or "").strip()
    if not ref:
        raise ValueError("Пустая ссылка на изображение.")

    local_path = resolve_local_image_path(ref)
    if local_path is not None:
        if not local_path.is_file():
            raise RuntimeError("Файл изображения не найден.")
        return local_path.read_bytes()

    if ref.startswith("data:"):
        try:
            _, encoded = ref.split(",", 1)
            return base64.b64decode(encoded)
        except (ValueError, base64.binascii.Error) as exc:
            raise RuntimeError("Не удалось декодировать изображение.") from exc

    try:
        response = requests.get(ref, timeout=60)
        response.raise_for_status()
        return response.content
    except requests.RequestException as exc:
        raise RuntimeError("Не удалось загрузить изображение.") from exc

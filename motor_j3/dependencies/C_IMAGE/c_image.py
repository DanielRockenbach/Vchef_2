"""C-IMAGE v0.1: ingestion and normalized RGB PNG for two independent pipelines.

Rules: C-IMAGE contains five compulsory fields.  Any operational status or error
is returned OUTSIDE that contract as part of ``CImageResult``.  Source originals
are never edited.  No model inference is performed here.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from PIL import Image, ImageOps, UnidentifiedImageError


_EXTERNAL_ID = re.compile(r"^ext_([0-9]{8})_([0-9]{3})$")
_DATASET_ID = re.compile(r"^ds_(fs103|n5k)_([a-z0-9-]+)_([a-z0-9-]+)$")
_REQUIRED = frozenset({"image_id", "image_path", "width_px", "height_px", "source"})


@dataclass(frozen=True)
class CImageResult:
    """Processing outcome; ``metadata`` alone is the C-IMAGE contract payload."""

    metadata: dict[str, Any]
    readable: bool
    error: str | None = None
    created_normalized_file: bool = False


def validate_image_id(image_id: str, source: str) -> None:
    """Reject invalid/mismatched J0 IDs; never silently substitute another ID."""
    if source not in {"external", "dataset"}:
        raise ValueError("source deve ser 'dataset' ou 'external'")
    if not isinstance(image_id, str):
        raise ValueError("image_id deve ser uma string")
    if source == "external":
        match = _EXTERNAL_ID.fullmatch(image_id)
        if match is None:
            raise ValueError("ID externo invalido: esperado ext_<aaaammdd>_<nnn>")
        try:
            datetime.strptime(match.group(1), "%Y%m%d")
        except ValueError as exc:
            raise ValueError("Data invalida em image_id externo") from exc
        return
    if _DATASET_ID.fullmatch(image_id) is None:
        raise ValueError("ID dataset invalido: ds_<fs103|n5k>_<split>_<stem>")


def _relative_path(root: Path, raw_path: str | Path, *, field: str) -> tuple[Path, str]:
    # Paths in the shared contract are relative to an experiment root.
    posix = str(raw_path).replace("\\", "/")
    requested = Path(posix)
    if not posix or requested.is_absolute() or posix.startswith("/") or ":" in posix:
        raise ValueError(f"{field} deve ser um caminho local relativo")
    # Do not accept parent navigation or silently traverse a symlink outside root.
    if any(part in {"..", "."} for part in requested.parts):
        raise ValueError(f"{field} nao pode usar '..' ou '.'")
    resolved = (root / requested).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f"{field} fora da raiz de experimento")
    return resolved, requested.as_posix()


def _checked_extras(optional_fields: Mapping[str, Any] | None) -> dict[str, Any]:
    if optional_fields is None:
        return {}
    if not isinstance(optional_fields, Mapping):
        raise ValueError("optional_fields deve ser um mapeamento")
    extra = dict(optional_fields)
    if any(not isinstance(k, str) or not k for k in extra):
        raise ValueError("Campos opcionais devem ter chaves string nao vazias")
    if _REQUIRED.intersection(extra) or "status" in extra:
        raise ValueError("Campos opcionais nao podem redefinir o contrato nem status")
    return extra


def _same_normalized_png(target: Path, expected: Image.Image) -> bool:
    try:
        with Image.open(target) as existing:
            return (
                existing.format == "PNG"
                and existing.mode == "RGB"
                and existing.size == expected.size
                and existing.getexif().get(274) is None
                and existing.tobytes() == expected.tobytes()
            )
    except (UnidentifiedImageError, OSError, ValueError):
        return False


def _write_once(target: Path, normalized: Image.Image) -> bool:
    """Create PNG without replacing an existing different image (J0 ID stability)."""
    if target.exists():
        if _same_normalized_png(target, normalized):
            return False
        raise FileExistsError(f"image_id ja corresponde a outra imagem: {target.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix="cimage_", suffix=".png", dir=target.parent, delete=False) as fp:
        temp = Path(fp.name)
    try:
        normalized.save(temp, format="PNG")
        try:
            with target.open("xb") as dst, temp.open("rb") as src:
                shutil.copyfileobj(src, dst)
        except FileExistsError:
            # Concurrent repeat is accepted only if it generated identical pixels.
            if _same_normalized_png(target, normalized):
                return False
            raise FileExistsError(f"image_id ja corresponde a outra imagem: {target.name}")
        except Exception:
            target.unlink(missing_ok=True)
            raise
    finally:
        temp.unlink(missing_ok=True)
    return True


def prepare_c_image(
    *,
    experiment_root: str | Path,
    image_path: str | Path,
    image_id: str,
    source: str,
    normalized_dir: str = "imagens_normalizadas",
    optional_fields: Mapping[str, Any] | None = None,
) -> CImageResult:
    """Read/normalize an image and return C-IMAGE v0.1 metadata.

    On a demonstrably illegible image, width_px and height_px are None (L1),
    image_path still points at the original and no PNG is generated.  Missing
    files, path mistakes, permission errors during writing and ID collisions
    are explicit errors, not silently treated as illegible photographs.
    """
    validate_image_id(image_id, source)
    extras = _checked_extras(optional_fields)
    root = Path(experiment_root).expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Raiz do experimento inexistente: {root}")
    src_path, src_rel = _relative_path(root, image_path, field="image_path")
    dest_folder, dest_dir_rel = _relative_path(root, normalized_dir, field="normalized_dir")
    if not src_path.is_file():
        raise FileNotFoundError(f"Arquivo de imagem nao encontrado: {src_rel}")

    try:
        with Image.open(src_path) as original:
            # L2: orientation before dimensions, presentation, or inference.
            oriented = ImageOps.exif_transpose(original)
            rgb = oriented.convert("RGB")
            rgb.load()  # force decode; truncated files are invalid
            # Create a clean RGB buffer so EXIF orientation cannot leak to PNG.
            normalized = Image.frombytes("RGB", rgb.size, rgb.tobytes())
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        metadata = dict(image_id=image_id, image_path=src_rel, width_px=None,
                        height_px=None, source=source)
        metadata.update(extras)
        return CImageResult(metadata, readable=False, error=f"{type(exc).__name__}: {exc}")

    dest_rel = (Path(dest_dir_rel) / f"{image_id}.png").as_posix()
    dest_path = (dest_folder / f"{image_id}.png").resolve()
    if not dest_path.is_relative_to(root):
        raise ValueError("Caminho de normalizacao fora da raiz")
    created = _write_once(dest_path, normalized)
    metadata = dict(image_id=image_id, image_path=dest_rel,
                    width_px=normalized.width, height_px=normalized.height,
                    source=source)
    metadata.update(extras)
    return CImageResult(metadata, readable=True, created_normalized_file=created)


def save_c_image_json(result: CImageResult, target_path: str | Path) -> Path:
    """Write ONLY the agreed contract fields (and caller-supplied optional fields)."""
    out = Path(target_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result.metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out

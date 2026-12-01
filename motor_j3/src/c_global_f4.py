"""B6.2: inference adapter for the *frozen* F4/B1 C-GLOBAL regressor.

Reference: original B1 notebook, using the selected f4_00_mse checkpoint.
This adapter does not retrain, recalibrate, clip negative predictions, or change
any C-* shared contract. In particular, no fixture prediction is a model result.

A verified model checkpoint must be supplied independently; this repository
never embeds trained weights. The only source of model identity is the
SHA-256 of the original selected checkpoint, verified before deserialization.
"""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Mapping, Any
from zipfile import ZipFile, BadZipFile
import math

from PIL import Image, UnidentifiedImageError

# Frozen in 05_avaliacao_final_regressao_B1.ipynb; never silently substitute.
F4_SELECTED_CKPT_SHA256 = "53d3c6dbfb5b50865e39d46f20c487b1c8e53c049bf7125f162ad551be756624"
F4_EXPERIMENT_ID = "f4_00_mse"
F4_ARCH = "mobilenet_v3_large"
MODEL_VERSION = f"{F4_EXPERIMENT_ID}__{F4_SELECTED_CKPT_SHA256[:12]}"

# Source B1: evaluation transform of the *already selected* checkpoint.
RESIZE_SHORT_SIDE = 256
CENTER_CROP = 224
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)

# Other frozen file hashes are checked if provided in the original phase-4 ZIP.
F4_B1_REFERENCE_HASHES = {
    "results/train_manifest_phase4.csv": "ccba790bbfe57516310aa534e779a298811817117cac16e18303ecadc30346cb",
    "results/val_manifest_phase4.csv": "08173da236fb83bee68f45ab6d75a58ecbc05157c71d21ea636fc488dbf10f3a",
    "results/selected_model_phase4.json": "c4b3d40f2b41171936b8ca36bab6bc55955186578c93208460349ef4c0e8cb81",
    "results/phase4_summary.json": "7552052e9932773f31cb03579c62c425a84494a8bf8a24cd74d17eeebdd5d096",
}


class CheckpointUnavailable(FileNotFoundError):
    """A selected, authentic F4 checkpoint has not been provided."""


class CheckpointMismatch(ValueError):
    """The supplied artifact is not the checkpoint frozen in F4/B1."""


class NormalizedImageMismatch(ValueError):
    """The C-IMAGE metadata or its normalized PNG do not agree."""


def _checkpoint_bytes(artifact: Path) -> bytes:
    if not artifact.is_file():
        raise CheckpointUnavailable(
            f"Checkpoint F4/B1 ausente: {artifact}. Forneca o arquivo "
            "best_model_selected.pt ou nutrition5k_phase4_artifacts.zip."
        )
    if artifact.suffix.lower() == ".pt":
        return artifact.read_bytes()
    if artifact.suffix.lower() != ".zip":
        raise CheckpointMismatch("Formato de checkpoint nao suportado (use .pt ou .zip).")
    try:
        with ZipFile(artifact) as archive:
            names = set(archive.namelist())
            target = "checkpoints/best_model_selected.pt"
            if target not in names:
                raise CheckpointMismatch(f"ZIP nao contem {target}.")
            if archive.getinfo(target).file_size > 250_000_000:
                raise CheckpointMismatch("Checkpoint excede limite de seguranca da leitura.")
            # F4 ZIP carries audited metadata; if included, verify it too.
            for name, expected in F4_B1_REFERENCE_HASHES.items():
                if name in names and sha256(archive.read(name)).hexdigest() != expected:
                    raise CheckpointMismatch(f"Evidencia F4 divergente: {name}")
            return archive.read(target)
    except BadZipFile as exc:
        raise CheckpointMismatch("ZIP de checkpoint invalido.") from exc


def _load_f4_checkpoint(artifact: Path):
    """Verify hash *before* any torch.load; weights_only prevents pickle code."""
    content = _checkpoint_bytes(artifact)
    if sha256(content).hexdigest() != F4_SELECTED_CKPT_SHA256:
        raise CheckpointMismatch(
            "SHA-256 nao corresponde ao checkpoint selecionado em F4/B1: "
            "nenhum modelo foi carregado."
        )
    import torch
    try:
        checkpoint = torch.load(BytesIO(content), map_location="cpu", weights_only=True)
    except Exception as exc:
        raise CheckpointMismatch("Checkpoint nao pode ser lido com weights_only=True.") from exc
    if not isinstance(checkpoint, dict):
        raise CheckpointMismatch("Formato interno do checkpoint invalido.")
    required = {
        "architecture": F4_ARCH,
        "experiment_id": F4_EXPERIMENT_ID,
        "image_size": 224,
        "train_rows": 2341,
        "val_rows": 414,
        "test_evaluated": False,
    }
    for key, expected in required.items():
        if checkpoint.get(key) != expected:
            raise CheckpointMismatch(f"Metadado F4 divergente: {key}.")
    if not isinstance(checkpoint.get("model_state_dict"), dict):
        raise CheckpointMismatch("Checkpoint sem model_state_dict valido.")
    return checkpoint


def _resolve_normalized_png(root: Path, meta: Mapping[str, Any]) -> Path:
    """Consume exactly the RGB PNG already normalized by C-IMAGE (no EXIF rotation)."""
    if not isinstance(meta, Mapping):
        raise NormalizedImageMismatch("Metadados C-IMAGE ausentes.")
    if not isinstance(meta.get("image_id"), str) or not meta["image_id"].strip():
        raise NormalizedImageMismatch("image_id ausente.")
    if meta.get("source") not in ("dataset", "external"):
        raise NormalizedImageMismatch("source C-IMAGE invalido.")
    w, h = meta.get("width_px"), meta.get("height_px")
    if (not isinstance(w, int) or isinstance(w, bool) or w < 1 or
        not isinstance(h, int) or isinstance(h, bool) or h < 1):
        raise NormalizedImageMismatch("Dimensoes C-IMAGE precisam ser inteiros positivos.")
    raw = meta.get("image_path")
    if not isinstance(raw, str) or not raw.strip() or "\\" in raw:
        raise NormalizedImageMismatch("image_path deve ser relativo POSIX.")
    rel = Path(raw)
    if rel.is_absolute() or any(p in ("..", ".") for p in rel.parts) or ":" in raw:
        raise NormalizedImageMismatch("image_path fora do experimento.")
    if rel.suffix.lower() != ".png" or rel.name != f"{meta['image_id']}.png":
        raise NormalizedImageMismatch("C-GLOBAL exige o PNG normalizado de C-IMAGE.")
    absolute = (root / rel).resolve()
    if not absolute.is_relative_to(root):
        raise NormalizedImageMismatch("image_path resolve fora do experimento.")
    if not absolute.is_file():
        raise NormalizedImageMismatch("PNG normalizado nao encontrado.")
    return absolute


class F4GlobalPredictor:
    """Callable predictor for B6Coordinator.rapid(prepared, predictor).

    CPU by default. Model / transforms are constructed once. Predictions are
    raw kcal, without clipping or target conversion as in the B1 protocol.
    The returned dict has exactly the five approved C-GLOBAL fields.
    """

    def __init__(self, *, experiment_root: str | Path, checkpoint: str | Path, device: str = "cpu"):
        self.root = Path(experiment_root).expanduser().resolve()
        if not self.root.is_dir():
            raise NotADirectoryError(self.root)
        artifact = Path(checkpoint).expanduser().resolve()
        checkpoint_state = _load_f4_checkpoint(artifact)
        import torch
        from torch import nn
        from torchvision.models import mobilenet_v3_large
        from torchvision import transforms
        self.torch = torch
        if device not in ("cpu", "cuda"):
            raise ValueError("device deve ser cpu ou cuda")
        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA solicitada, mas indisponivel")
        self.device = torch.device(device)
        model = mobilenet_v3_large(weights=None)
        in_features = model.classifier[0].in_features
        model.classifier = nn.Sequential(nn.Dropout(p=0.20), nn.Linear(in_features, 1))
        try:
            model.load_state_dict(checkpoint_state["model_state_dict"], strict=True)
        except Exception as exc:
            raise CheckpointMismatch("Pesos nao correspondem a arquitetura MobileNetV3-Large F4.") from exc
        for param in model.parameters():
            param.requires_grad_(False)
        self.model = model.eval().to(self.device)
        self.transform = transforms.Compose([
            transforms.Resize(RESIZE_SHORT_SIDE),
            transforms.CenterCrop(CENTER_CROP),
            transforms.ToTensor(),
            transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
        ])
        self.model_version = MODEL_VERSION

    def __call__(self, c_image: Mapping[str, Any]) -> dict:
        image_id = c_image.get("image_id") if isinstance(c_image, Mapping) else None
        if not isinstance(image_id, str) or not image_id.strip():
            raise NormalizedImageMismatch("image_id ausente.")
        payload = {
            "image_id": image_id,
            "predicted_total_kcal": None,
            "model_version": self.model_version,
            "status": "error",
            "source": "regression_image_global",
        }
        if c_image.get("width_px") is None and c_image.get("height_px") is None:
            payload["status"] = "invalid_image"
            return payload
        path = _resolve_normalized_png(self.root, c_image)
        try:
            with Image.open(path) as img:
                if (img.format != "PNG" or img.mode != "RGB" or
                    img.size != (c_image["width_px"], c_image["height_px"]) or
                    img.getexif().get(274) is not None):
                    raise NormalizedImageMismatch("PNG nao corresponde ao C-IMAGE normalizado.")
                # No second EXIF transpose. C-IMAGE already owns orientation.
                x = self.transform(img).unsqueeze(0)
        except (UnidentifiedImageError, OSError) as exc:
            raise NormalizedImageMismatch("Falha na leitura do PNG normalizado.") from exc
        with self.torch.inference_mode():
            raw = self.model(x.to(self.device))
            if raw.shape != (1, 1):
                raise RuntimeError("Regressor F4 retornou dimensoes inesperadas.")
            value = float(raw[0, 0].detach().cpu())
        # B1 explicitly forbids postprocess clipping. Invalid raw values are
        # unavailable in C-GLOBAL and do not invalidate a separate TACO result.
        if not math.isfinite(value) or value < 0:
            return payload
        payload["predicted_total_kcal"] = value
        payload["status"] = "ok"
        return payload

"""B6.3/J3: adapter for Integrante A's *unchanged* C-SEG-v0.1 exporter.

Only C-IMAGE normalized RGB PNGs may enter this adapter. The random-weight
mode is explicitly for structural tests; it is NEVER an accuracy experiment.
An A3 checkpoint is accepted only by its SHA-256 (published by Integrante A).
The mask path is the A-exporter's *provisional* cseg/<image_id>_mask.png.
"""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping
import sys

from PIL import Image

from src.c_global_f4 import _resolve_normalized_png, NormalizedImageMismatch

A_EXPORT_SHA256 = '5390dd6276094edaadee4f2f270b1cc541a638044a2a1993008d1f9df20dcd82'
A_VALIDATOR_SHA256 = 'c86a9aba89f6f9de8a206ca7f1a69079070a1cdbf2d243402134927e2db91976'
A3_BEST_SHA256 = '5dc14d80683da89c8a4a057e221938a37e90f803974ec8e1a16427be04fb60d6'
STRUCTURAL_MODEL_VERSION = 'j3_structural_random_weights_NOT_ACCURACY'


class A3CheckpointUnavailable(FileNotFoundError):
    """The A3 selected checkpoint was not delivered with this package."""


class A3CheckpointMismatch(ValueError):
    """A supplied A3 model differs from the checkpoint documented by A."""


class AContractSourceMismatch(ValueError):
    """A C-SEG exporter/validator differs from the version approved for J3."""


def _load_a_modules(code_dir: Path):
    import importlib
    code_dir = code_dir.resolve()
    expected = {'cseg_export.py': A_EXPORT_SHA256, 'validar_cseg.py': A_VALIDATOR_SHA256}
    for name, checksum in expected.items():
        p = code_dir / name
        if not p.is_file() or sha256(p.read_bytes()).hexdigest() != checksum:
            raise AContractSourceMismatch(f'Fonte A nao corresponde ao arquivo versionado: {name}')
    if str(code_dir) not in sys.path:
        sys.path.insert(0, str(code_dir))
    exporter = importlib.import_module('cseg_export')
    validator = importlib.import_module('validar_cseg')
    if Path(exporter.__file__).resolve() != code_dir / 'cseg_export.py':
        raise AContractSourceMismatch('Outro modulo cseg_export ja estava carregado.')
    if Path(validator.__file__).resolve() != code_dir / 'validar_cseg.py':
        raise AContractSourceMismatch('Outro modulo validar_cseg ja estava carregado.')
    return exporter, validator


class AExportSegmenter:
    """Call original A exporter, preserving shared C-SEG and C-IMAGE contracts."""

    def __init__(
        self,
        *,
        experiment_root: str | Path,
        a_code_dir: str | Path,
        label_map_csv: str | Path,
        model: Any,
        model_version: str,
        device: str = 'cpu',
        structural_only: bool = True,
    ) -> None:
        root = Path(experiment_root).expanduser().resolve()
        if not root.is_dir():
            raise NotADirectoryError(root)
        if not isinstance(model_version, str) or not model_version.strip():
            raise ValueError('model_version obrigatorio')
        self.root = root
        self.device = device
        self.model = model
        self.model_version = model_version
        self.structural_only = structural_only
        self.exporter, self.validator = _load_a_modules(Path(a_code_dir))
        self.labels = self.exporter.carregar_label_map(label_map_csv)

    @classmethod
    def from_verified_a3(
        cls, *, checkpoint: str | Path, experiment_root: str | Path,
        a_code_dir: str | Path, label_map_csv: str | Path, device: str = 'cpu',
    ) -> 'AExportSegmenter':
        p = Path(checkpoint).expanduser().resolve()
        if not p.is_file():
            raise A3CheckpointUnavailable('Falta best.pt da A3. Solicitar entrega A5 ao integrante A.')
        actual = sha256(p.read_bytes()).hexdigest()
        if actual != A3_BEST_SHA256:
            raise A3CheckpointMismatch('best.pt nao corresponde ao SHA-256 declarado pelo A.')
        exporter, _ = _load_a_modules(Path(a_code_dir))
        # A's version-pinned original loader deserializes the A3 checkpoint.
        model, version = exporter.carregar_modelo(p, device=device)
        return cls(experiment_root=experiment_root, a_code_dir=a_code_dir,
                   label_map_csv=label_map_csv, model=model,
                   model_version=version, device=device, structural_only=False)

    @classmethod
    def for_structural_tests(
        cls, *, experiment_root: str | Path, a_code_dir: str | Path,
        label_map_csv: str | Path, device: str = 'cpu',
    ) -> 'AExportSegmenter':
        # Explicit opt-in only. A random model is NOT a provisional trained A5.
        import torch
        from torchvision.models.segmentation import deeplabv3_mobilenet_v3_large
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(0)
            model = deeplabv3_mobilenet_v3_large(
                weights=None, weights_backbone=None, num_classes=104,
                aux_loss=False,
            ).eval().to(device)
        return cls(experiment_root=experiment_root, a_code_dir=a_code_dir,
                   label_map_csv=label_map_csv, model=model,
                   model_version=STRUCTURAL_MODEL_VERSION,
                   device=device, structural_only=True)

    def _verify_normalized_input(self, meta: Mapping[str, Any]) -> None:
        # Error states are already bypassed by B6Coordinator; no synthetic masks
        # may be created when C-IMAGE found an illegible original.
        png = _resolve_normalized_png(self.root, meta)
        with Image.open(png) as img:
            if (img.format != 'PNG' or img.mode != 'RGB' or
                img.size != (meta['width_px'], meta['height_px']) or
                img.getexif().get(274) is not None):
                raise NormalizedImageMismatch('C-SEG requer PNG RGB sem EXIF e dimensoes coerentes.')

    def __call__(self, meta: Mapping[str, Any]) -> dict:
        self._verify_normalized_input(meta)
        iid = meta['image_id']
        # A exporter currently writes to cseg/<image_id>_mask.png. Avoid silent
        # overwrites and accidental mixing of random/real results.
        target = (self.root / 'cseg' / f'{iid}_mask.png').resolve()
        if not target.is_relative_to(self.root):
            raise ValueError('Destino da mascara fora da raiz do experimento')
        if target.exists():
            raise FileExistsError('Mascara C-SEG ja existente; use nova raiz de experimento.')
        out = self.exporter.exportar(dict(meta), self.root, self.model,
                                    self.model_version, self.labels, device=self.device)
        errors = self.validator.validar_cseg(out, self.root, self.labels, dict(meta))
        if errors:
            raise ValueError('C-SEG nao passou no validador oficial de A: ' + '; '.join(errors))
        return out

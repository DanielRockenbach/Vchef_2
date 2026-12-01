"""J3 real A5 integration without changing A's exporter or J1/J2 contracts.

The A5 source and checkpoint are SHA-pinned. A's exporter is used as-is;
checkpoint deserialization uses restricted torch weights-only loading because
PyTorch's original checkpoint stores the innocuous TorchVersion metadata.
Mask folder is the PROVISIONAL A5 default ('cseg'), pending joint C2 approval.
"""
from __future__ import annotations

import importlib.util
from hashlib import sha256
from pathlib import Path
from typing import Mapping

from PIL import Image

from src.c_global_f4 import _resolve_normalized_png, NormalizedImageMismatch
from src.j3_workflow import J3Workflow

A5_EXPORT_SHA256 = '2fb91273a7af8ff9ef7c29986c427afea2a1aea754160858cd64eaad596b9a23'
A5_VALIDATOR_SHA256 = 'c86a9aba89f6f9de8a206ca7f1a69079070a1cdbf2d243402134927e2db91976'
A5_CONGEL_SHA256 = '6ec135f30bbc48858d35210c592aaf8800b5e67249a77c8b345266c87a2ced00'
A5_LABELS_SHA256 = '6f89233c60bb6496974b1de2a4c3694a2bbc9ccff77c000c12218e4635a8d477'
A3_MODEL_SHA256 = '5dc14d80683da89c8a4a057e221938a37e90f803974ec8e1a16427be04fb60d6'
A5_MODEL_VERSION = 'deeplabv3_mnv3l_fs103_A3_ep34_sha-5dc14d80683d'


def _check(path: str | Path, expected: str) -> Path:
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    actual = sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f'Arquivo A5 com SHA-256 inesperado: {path.name}: {actual}')
    return path


def _load_exporter(path: Path):
    spec = importlib.util.spec_from_file_location('j3_verified_a5_cseg_export', path)
    if spec is None or spec.loader is None:
        raise RuntimeError('Falha ao importar exportador A5')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class A5RealSegmenter:
    """Adapter callable for the real A5 checkpoint, with human review enabled."""
    structural_only = False
    validation_scope = 'a5_real_checkpoint_sha_verified'

    def __init__(self, *, experiment_root: str | Path, checkpoint: str | Path,
                 a5_dir: str | Path, label_map_csv: str | Path, device: str = 'cpu',
                 mask_dir: str = 'cseg'):
        import torch
        from torch.torch_version import TorchVersion
        from torchvision.models.segmentation import deeplabv3_mobilenet_v3_large

        self.root = Path(experiment_root).resolve()
        if not self.root.is_dir():
            raise NotADirectoryError(self.root)
        if mask_dir != 'cseg':
            raise ValueError('Pasta de mascaras ainda nao acordada em C2; manter cseg.')
        self.mask_dir = mask_dir
        self.device = device
        a5_dir = Path(a5_dir).resolve()
        exp_path = _check(a5_dir / 'codigo/cseg_export.py', A5_EXPORT_SHA256)
        _check(a5_dir / 'codigo/validar_cseg.py', A5_VALIDATOR_SHA256)
        congel_path = _check(a5_dir / 'congelamento/congelamento.json', A5_CONGEL_SHA256)
        label_map_csv = _check(label_map_csv, A5_LABELS_SHA256)
        ckpt_path = _check(checkpoint, A3_MODEL_SHA256)

        self.exporter = _load_exporter(exp_path)
        self.congel = self.exporter.carregar_congelamento(congel_path)
        self.labels = self.exporter.carregar_label_map(label_map_csv)
        if (self.congel['checkpoint_sha256'] != A3_MODEL_SHA256 or
            self.congel['model_version'] != A5_MODEL_VERSION or
            self.congel['tau_score_baixo'] != .63 or
            len(self.congel['classes_fracas']) != 61 or
            47 not in self.congel['classes_fracas']):
            raise ValueError('Congelamento A4 divergente do aprovado.')
        with torch.serialization.safe_globals([TorchVersion]):
            state = torch.load(ckpt_path, map_location='cpu', weights_only=True)
        if state.get('label_map_version') != 'fs103-v0.1' or int(state.get('epoca', -1)) != 34:
            raise ValueError('Checkpoint com epoca/label map incoerentes.')
        model = deeplabv3_mobilenet_v3_large(
            weights=None, weights_backbone=None, num_classes=104, aux_loss=False
        )
        model.load_state_dict(state['model'], strict=True)
        self.model = model.eval().to(device)
        self.model_version = A5_MODEL_VERSION

    def __call__(self, ci: Mapping) -> dict:
        path = _resolve_normalized_png(self.root, ci)
        with Image.open(path) as im:
            if (im.format != 'PNG' or im.mode != 'RGB' or
                im.size != (ci['width_px'], ci['height_px']) or
                im.getexif().get(274) is not None):
                raise NormalizedImageMismatch('A5 deve receber PNG RGB normalizado sem EXIF Orientation.')
        target = self.root / self.mask_dir / f"{ci['image_id']}_mask.png"
        if target.exists():
            raise FileExistsError('Mascara ja existe: use uma raiz nova para preservar evidencias.')
        cs = self.exporter.exportar(dict(ci), self.root, self.model, self.model_version,
                                   self.labels, device=self.device, limiares=self.congel,
                                   pasta_mascaras=self.mask_dir)
        if cs['status'] in ('ok', 'no_food'):
            if cs['model_version'] != self.model_version:
                raise ValueError('C-SEG com versao de modelo inesperada')
            for g in cs['groups']:
                expected = self.exporter.motivos_revisao(
                    g['class_id'], g['demo_status'], g['score'], self.congel
                )
                if expected != g['review_reasons']:
                    raise ValueError('Motivos de revisao nao correspondem a A4.')
        return cs


class J3A5Workflow(J3Workflow):
    """Keep original J3 orchestration; correct only the A5 reporting metadata."""
    def run(self, **kwargs) -> dict:
        out = super().run(**kwargs)
        if self.segmenter is not None and not getattr(self.segmenter, 'structural_only', True):
            out['validation_scope'] = getattr(self.segmenter, 'validation_scope')
            out['limitations'] = [s for s in out['limitations'] if not s.startswith('A4/A5 e validacao')]
            out['limitations'].append(
                'C-SEG real A5 executado; acuracia externa nao foi medida com mascaras de referencia.'
            )
            out['limitations'].append(
                'O modo detalhado requer confirmacao humana do alimento, preparo e massa.'
            )
        return out

"""J3 notebook integration envelope; never a replacement for approved contracts.

Coordinates C-IMAGE exactly once, F4 C-GLOBAL and A C-SEG separately.
Without a real A5 checkpoint, structural segmentation is explicitly labeled.
No masses or foods are invented, and CNN kcal are never added to TACO kcal.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.b6_orchestrator import B6Coordinator, save_internal_result


@dataclass
class J3Workflow:
    coordinator: B6Coordinator
    global_predictor: Any = None
    segmenter: Any = None

    def run(self, *, image_path: str, image_id: str, source: str = 'external',
            choices: list[dict] | None = None,
            excluded: list[str] | None = None) -> dict:
        """Execute two modes; choices are provided by a human, never inferred.

        The random-weight C-SEG adapter deliberately rejects nutritional
        confirmations: its classifications are meaningless.
        """
        if self.segmenter is not None and getattr(self.segmenter, 'structural_only', False):
            if choices or excluded:
                raise ValueError('Nao calcular TACO sobre classificacoes de pesos aleatorios.')
        prepared = self.coordinator.prepare(image_path=image_path,
                                            image_id=image_id, source=source)
        rapid = self.coordinator.rapid(prepared, self.global_predictor)
        global_result = rapid['c_global'] if rapid['status'] == 'ok' else None
        detailed = self.coordinator.detailed(
            prepared,
            segmenter=self.segmenter,
            choices=choices,
            excluded=excluded,
            global_prediction=global_result,
        )
        seg_mode = ('unavailable' if self.segmenter is None else
                    'structural_random_weights' if getattr(self.segmenter, 'structural_only', False) else
                    'A3_checkpoint_pending_A5_acceptance')
        return {
            'image_id': image_id,
            'validation_scope': seg_mode,
            'image_prepared_once': True,
            'c_image': dict(prepared.metadata),
            'rapid': rapid,
            'detailed': detailed,
            'limitations': [
                'Resultado CNN e calculo TACO sao independentes; nao somar.',
                'Apenas itens com revisao e massa humana confirmada permitem calculo TACO.',
                *(['C-SEG usa pesos ALEATORIOS: somente geometria e contratos, nao reconhece alimentos.']
                  if seg_mode == 'structural_random_weights' else []),
                *(['A4/A5 e validacao J3 com fotografias reais ainda pendentes.']
                  if seg_mode != 'unavailable' else ['C-SEG real nao foi fornecido.']),
            ],
        }

    @staticmethod
    def save(result: dict, *, experiment_root: str | Path,
             output_rel: str = 'results/J3/integracao.json') -> Path:
        root = Path(experiment_root).resolve()
        p = Path(output_rel)
        if p.is_absolute() or '..' in p.parts or ':' in output_rel:
            raise ValueError('output_rel deve permanecer dentro da raiz do experimento')
        target = (root / p).resolve()
        if not target.is_relative_to(root):
            raise ValueError('Destino de resultado fora do experimento')
        return save_internal_result(result, target)

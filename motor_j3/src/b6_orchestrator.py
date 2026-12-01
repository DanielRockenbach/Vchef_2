"""B6 v0.1 — notebook-level orchestration of approved C-* contracts.

This is an INTERNAL coordination layer, not a new shared contract, API or UI.
The orchestration never estimates grams, invents a food, or adds the CNN and
TACO totals. C-IMAGE and B4 are injected as pre-existing components.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Mapping

EXPECTED_SEG_CONTRACT = 'C-SEG-v0.1'
EXPECTED_LABEL_MAP = 'fs103-v0.1'
SEG_STATES = {'ok', 'no_food', 'invalid_image', 'error'}


class ContractMismatch(ValueError):
    """An integration boundary returned incompatible IDs or metadata."""


class B6Coordinator:
    def __init__(
        self,
        *,
        experiment_root: str | Path,
        prepare_c_image: Callable[..., Any],
        b4_backend: Any,
        validate_c_seg: Callable[[dict, Path, dict], list[str]],
    ) -> None:
        root = Path(experiment_root).resolve()
        if not root.is_dir():
            raise NotADirectoryError(root)
        self.root = root
        self.prepare_image = prepare_c_image
        self.b4 = b4_backend
        self.validate_seg = validate_c_seg

    def prepare(self, *, image_path: str, image_id: str, source: str = 'external') -> Any:
        """Call approved C-IMAGE exactly once per image ID (Option A)."""
        return self.prepare_image(
            experiment_root=self.root,
            image_path=image_path,
            image_id=image_id,
            source=source,
            normalized_dir='imagens_normalizadas',
        )

    @staticmethod
    def _base(prepared: Any, mode: str) -> dict:
        return {
            'mode': mode, 'image_id': prepared.metadata['image_id'],
            'c_image': dict(prepared.metadata),
            'c_global': None, 'c_seg': None, 'c_review': None, 'c_meal': None,
            'status': 'unavailable', 'warnings': [],
        }

    def rapid(self, prepared: Any, predictor: Callable[[dict], dict] | None = None) -> dict:
        """CNN prediction without mass/review; no fake kcal when model is missing."""
        result = self._base(prepared, 'rapid')
        if not prepared.readable:
            result['status'] = 'invalid_image'
            result['warnings'].append('Imagem ilegivel (L1): inferencia global nao executada.')
            return result
        if predictor is None:
            result['warnings'].append('C-GLOBAL real nao fornecido: estimativa indisponivel.')
            return result
        try:
            raw = predictor(dict(prepared.metadata))
        except Exception as exc:
            result['status'] = 'error'
            result['warnings'].append(f'Falha na execucao independente C-GLOBAL: {type(exc).__name__}')
            return result
        try:
            checked, warnings = self.b4.validate_global(raw, result['image_id'])
        except ValueError as exc:
            raise ContractMismatch(f'C-GLOBAL fora do contrato aprovado: {exc}') from exc
        result['c_global'] = checked
        result['warnings'].extend(warnings)
        if checked is not None and checked.get('status') == 'ok':
            result['status'] = 'ok'
        else:
            result['status'] = 'error'
            result['warnings'].append('C-GLOBAL nao forneceu kcal valida.')
        return result

    def detailed(
        self,
        prepared: Any,
        *,
        segmenter: Callable[[dict], dict] | None,
        choices: list[dict] | None = None,
        excluded: list[str] | None = None,
        global_prediction: dict | None = None,
    ) -> dict:
        """Segmentation, human review and exact B4 nutritional calculation.

        The segmenter is an injected real-model adapter (J3) or an explicitly
        labeled J2 *synthetic* provider (software tests only).  Choices must
        come from human confirmations or be explicitly labeled synthetic.
        """
        result = self._base(prepared, 'detailed')
        if not prepared.readable:
            result['status'] = 'invalid_image'
            result['warnings'].append('Imagem ilegivel (L1): inferencia e TACO nao executados.')
            return result
        if segmenter is None:
            result['warnings'].append('C-SEG nao fornecido: nao ha itens para revisar/calcular.')
            return result
        try:
            cseg = segmenter(dict(prepared.metadata))
        except Exception as exc:
            result['status'] = 'error'
            result['warnings'].append(f'Falha na execucao independente C-SEG: {type(exc).__name__}')
            return result
        self._check_c_seg(cseg, prepared.metadata)
        problems = self.validate_seg(cseg, self.root, prepared.metadata)
        if problems:
            raise ContractMismatch('C-SEG recusado pelo validador de A: ' + '; '.join(problems))
        result['c_seg'] = cseg
        if cseg['status'] != 'ok' and (choices or excluded):
            raise ContractMismatch('C-SEG sem grupos validos: nao aplicar escolhas nem exclusoes.')
        # Do not silently create the unapproved "manual selection on model
        # failure" workflow. C-MEAL may still report no_food/error as B4.
        try:
            reviews = self.b4.create_review(cseg, [] if choices is None else choices, excluded)
            meal = self.b4.calculate_meal(cseg, reviews, global_prediction)
        except ValueError as exc:
            raise ContractMismatch(f'C-REVIEW/C-MEAL recusado pela B4: {exc}') from exc
        if meal.get('image_id') != result['image_id']:
            raise ContractMismatch('C-MEAL image_id nao coincide com C-IMAGE.')
        result['c_review'] = reviews
        result['c_meal'] = meal
        result['c_global'] = meal.get('global_prediction')
        result['status'] = meal['status']
        result['warnings'].extend(meal['warnings'])
        return result

    @staticmethod
    def _check_c_seg(cseg: Any, ci: Mapping[str, Any]) -> None:
        if not isinstance(cseg, dict):
            raise ContractMismatch('C-SEG deve devolver um objeto JSON.')
        if cseg.get('image_id') != ci['image_id']:
            raise ContractMismatch('C-SEG e C-IMAGE possuem image_id diferente.')
        if cseg.get('contract_version') != EXPECTED_SEG_CONTRACT:
            raise ContractMismatch('Versao C-SEG diferente de v0.1.')
        if cseg.get('label_map_version') != EXPECTED_LABEL_MAP:
            raise ContractMismatch('Taxonomia diferente de fs103-v0.1.')
        if cseg.get('status') not in SEG_STATES:
            raise ContractMismatch('Status C-SEG invalido.')
        if (cseg.get('width_px'), cseg.get('height_px')) != (ci['width_px'], ci['height_px']):
            raise ContractMismatch('Dimensoes C-IMAGE e C-SEG nao coincidem.')


def save_internal_result(result: dict, target: str | Path) -> Path:
    """Save demo evidence, NEVER to be confused with a shared C-* contract."""
    out = Path(target)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf8')
    return out

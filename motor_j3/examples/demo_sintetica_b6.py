"""Reproducible *synthetic J2* demonstration for B6. No model is executed.

Do not use the 250 kcal fixture as a prediction or human measurement.
Run from the B6 package root: python examples/demo_sintetica_b6.py
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE))
sys.path.insert(0, str(PACKAGE / 'dependencies/C_IMAGE'))
from c_image import prepare_c_image
from src.b4_bridge import B4Bridge
from src.b6_orchestrator import B6Coordinator, save_internal_result
from src.a_validator import make_j2_seg_validator


def run_demo(workdir: Path | None = None) -> list[dict]:
    """Renders the 5 synthetic A/J2 examples through validated C-IMAGE + B4."""
    if workdir is None:
        workdir = PACKAGE / 'results/B6_J2_sintetico'
    workdir = Path(workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    orig = PACKAGE / 'fixtures/j2'
    for folder in ('imagens','cseg'):
        shutil.copytree(orig / folder, workdir / folder, dirs_exist_ok=True)
    bridge = B4Bridge.load(PACKAGE / 'dependencies/B4')
    validator = make_j2_seg_validator(
        PACKAGE / 'dependencies/A_J2/codigo',
        orig / 'label_map/fs103-v0.1.csv',
    )
    app = B6Coordinator(
        experiment_root=workdir,
        prepare_c_image=prepare_c_image,
        b4_backend=bridge,
        validate_c_seg=validator,
    )
    summaries = []
    for number in range(1,6):
        iid = f'ext_20261126_{number:03d}'
        image = app.prepare(image_path=f'imagens/{iid}.jpg', image_id=iid)
        def fictitious_global(meta):
            # Test double, NEVER a CNN output.  Uses synthetic 250 kcal.
            return {
                'image_id': meta['image_id'],
                'predicted_total_kcal': 250.0,
                'model_version': 'teste_sintetico_sem_inferencia',
                'status': 'ok', 'source': 'regression_image_global',
                'synthetic_fixture': True,
            }
        fast = app.rapid(image, fictitious_global)
        def archived_cseg(meta):
            # Recorded J2 C-SEG is artificial. Not an A3/A5 inference.
            with (orig / f'json/{meta["image_id"]}_C-SEG.json').open(encoding='utf8') as f:
                return json.load(f)
        choices = []
        if number in (1,2):
            for cid, record, mass, name in [
                (66, '3', 120.0, 'Arroz, tipo 1, cozido'),
                (84, '109', 80.0, 'Cenoura, cozida'),
            ]:
                choices.append({
                    'group_id': f'{iid}_c{cid}', 'source_record_id': record,
                    'mass_g': mass, 'alimento_confirmado': name,
                    'justificativa_revisao': 'Fixture J2: valor hipotetico, nao foi medido.',
                    'synthetic_fixture': True,
                })
        detailed = app.detailed(
            image, segmenter=archived_cseg, choices=choices,
            global_prediction=fast['c_global'],
        )
        output_folder = workdir / 'casos' / iid
        save_internal_result(fast, output_folder / 'modo_rapido.json')
        save_internal_result(detailed, output_folder / 'modo_detalhado.json')
        kcal = (detailed['c_meal'] or {}).get('total_from_items')
        summary = {
            'image_id': iid, 'readable': image.readable,
            'fast_status': fast['status'], 'detail_status': detailed['status'],
            'taco_kcal_hipotetica': kcal['kcal'] if kcal else None,
            'cnn_kcal_sintetica': (fast.get('c_global') or {}).get('predicted_total_kcal'),
        }
        summaries.append(summary)
        print(f'{iid} | rapida={summary["fast_status"]} | detalhada={summary["detail_status"]} | '
              f'TACO sintético={summary["taco_kcal_hipotetica"]}')
    (workdir / 'resumo_sintetico.json').write_text(
        json.dumps({'scenario':'J2_synthetic_no_real_models', 'cases':summaries},
                   ensure_ascii=False, indent=2, allow_nan=False) + '\n',
        encoding='utf8',
    )
    return summaries


if __name__ == '__main__':
    run_demo()

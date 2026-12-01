"""Run J3 structural integration and optionally the verified F4 and A3 models.

Examples:
  python examples/run_j3_b6_3.py --root . --image fixtures/j2/imagens/ext_20261126_001.jpg \
    --image-id ext_20261126_001 --f4 nutrition5k_phase4_artifacts.zip --structural-seg

This is NOT a finished J3 scientific validation. Without --a3 the C-SEG
can only use explicitly opted-in random weights (contract/geometry tests).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / 'dependencies/C_IMAGE'))

from c_image import prepare_c_image
from src.a_validator import make_j2_seg_validator
from src.b4_bridge import B4Bridge
from src.b6_orchestrator import B6Coordinator
from src.c_global_f4 import F4GlobalPredictor
from src.j3_seg_adapter import AExportSegmenter
from src.j3_workflow import J3Workflow


def main(argv=None):
    p = argparse.ArgumentParser(description='J3 / B6.3 - integracao real CNN F4 e C-SEG A, quando disponivel')
    p.add_argument('--root', type=Path, default=PROJECT,
                   help='Raiz unica de experimento; imagens e mascaras sao relativas a ela')
    p.add_argument('--image', required=True, help='Fotografia de entrada relativa a --root')
    p.add_argument('--image-id', required=True)
    p.add_argument('--source', default='external', choices=['dataset', 'external'])
    p.add_argument('--f4', type=Path, help='ZIP da Fase 4 ou best_model_selected.pt autenticado')
    group = p.add_mutually_exclusive_group()
    group.add_argument('--structural-seg', action='store_true',
                       help='C-SEG com pesos ALEATORIOS somente para teste estrutural')
    group.add_argument('--a3', type=Path, help='best.pt autentico de A (ainda sujeito a A4/A5)')
    p.add_argument('--choices', type=Path, help='JSON com escolhas reais confirmadas pelo usuario (somente --a3)')
    p.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    p.add_argument('--result', help='Caminho relativo para JSON interno (padrao: results/J3/<id>/integracao.json)')
    args = p.parse_args(argv)
    if args.choices and not args.a3:
        p.error('--choices exige C-SEG real --a3; nunca usar revisoes com pesos aleatorios')
    choices = None
    if args.choices:
        choices = json.loads(args.choices.read_text(encoding='utf8'))
        if not isinstance(choices, list):
            p.error('--choices deve ser lista JSON de confirmacoes humanas')
    root = args.root.expanduser().resolve()
    try:
        deps_a = PROJECT / 'dependencies/A_J2/codigo'
        labels = PROJECT / 'fixtures/j2/label_map/fs103-v0.1.csv'
        b4 = B4Bridge.load(PROJECT / 'dependencies/B4')
        validator = make_j2_seg_validator(deps_a, labels)
        coordinator = B6Coordinator(experiment_root=root, prepare_c_image=prepare_c_image,
                                    b4_backend=b4, validate_c_seg=validator)
        global_predictor = (F4GlobalPredictor(experiment_root=root, checkpoint=args.f4, device=args.device)
                            if args.f4 else None)
        seg = None
        seg_args = dict(experiment_root=root, a_code_dir=deps_a,
                        label_map_csv=labels, device=args.device)
        if args.structural_seg:
            seg = AExportSegmenter.for_structural_tests(**seg_args)
        elif args.a3:
            seg = AExportSegmenter.from_verified_a3(checkpoint=args.a3, **seg_args)
        workflow = J3Workflow(coordinator, global_predictor, seg)
        report = workflow.run(image_path=args.image, image_id=args.image_id,
                              source=args.source, choices=choices)
        out_rel = args.result or f'results/J3/{args.image_id}/integracao.json'
        out = workflow.save(report, experiment_root=root, output_rel=out_rel)
        print(json.dumps({
            'image_id': report['image_id'],
            'validation_scope': report['validation_scope'],
            'rapid_status': report['rapid']['status'],
            'rapid_kcal': ((report['rapid']['c_global'] or {}).get('predicted_total_kcal')),
            'detailed_status': report['detailed']['status'],
            'mask_path': ((report['detailed']['c_seg'] or {}).get('mask_path')),
            'nutritional_total': ((report['detailed']['c_meal'] or {}).get('total_from_items')),
            'output': str(out),
        }, ensure_ascii=False, indent=2, allow_nan=False))
        if args.structural_seg:
            print('AVISO: pesos aleatorios no C-SEG. Nao avalia a qualidade da segmentacao nem conclui J3.')
        if not args.f4:
            print('AVISO: sem CNN F4 autenticada; estimativa rapida indisponivel.')
        if not args.a3:
            print('AVISO: A4/A5 (C-SEG com pesos reais) ainda pendentes.')
        return 0
    except Exception as exc:
        print(f'J3 BLOQUEADO: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())

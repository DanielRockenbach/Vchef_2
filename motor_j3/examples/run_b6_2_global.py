"""B6.2 real C-GLOBAL with the user-supplied, SHA-pinned F4 checkpoint.

No checkpoint => fails explicitly. Never silently switches to a fixture.
Usage: python examples/run_b6_2_global.py --root . --image fotos/minha_refeicao.jpg \
  --image-id ext_20261126_101 --checkpoint /path/to/nutrition5k_phase4_artifacts.zip
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT_CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_CODE))
sys.path.insert(0, str(ROOT_CODE / 'dependencies/C_IMAGE'))
from c_image import prepare_c_image
from src.c_global_f4 import F4GlobalPredictor, CheckpointUnavailable, CheckpointMismatch
from src.b6_orchestrator import B6Coordinator, save_internal_result
from src.b4_bridge import B4Bridge
from src.a_validator import make_j2_seg_validator


def main() -> int:
    parser = argparse.ArgumentParser(description='B6.2 - C-GLOBAL real, sem valores simulados')
    parser.add_argument('--root', type=Path, default=ROOT_CODE, help='raiz que contem a foto relativa')
    parser.add_argument('--image', required=True, help='caminho da fotografia relativo a --root')
    parser.add_argument('--image-id', required=True, help='ID no contrato C-IMAGE')
    parser.add_argument('--source', choices=['external', 'dataset'], default='external')
    parser.add_argument('--checkpoint', type=Path, required=True,
                        help='best_model_selected.pt ou ZIP F4/B1 com checkpoint')
    parser.add_argument('--device', choices=['cpu', 'cuda'], default='cpu')
    parser.add_argument('--output', default='results/B6_2_C_GLOBAL_real/rapido.json')
    args=parser.parse_args()
    try:
        # Verify checkpoint before any image preparation or output file creation.
        predictor=F4GlobalPredictor(experiment_root=args.root,
                                     checkpoint=args.checkpoint,device=args.device)
        b4=B4Bridge.load(ROOT_CODE/'dependencies/B4')
        validator=make_j2_seg_validator(ROOT_CODE/'dependencies/A_J2/codigo',
                                         ROOT_CODE/'fixtures/j2/label_map/fs103-v0.1.csv')
        coordinator=B6Coordinator(experiment_root=args.root,prepare_c_image=prepare_c_image,
                                  b4_backend=b4,validate_c_seg=validator)
        ci=coordinator.prepare(image_path=args.image,image_id=args.image_id,source=args.source)
        result=coordinator.rapid(ci,predictor)
        target=Path(args.output)
        if not target.is_absolute():target=args.root/target
        save_internal_result(result,target)
        print(json.dumps(result,indent=2,ensure_ascii=False))
        print('Resultado B6 (interno), salvo em:',target.resolve())
        print('Aviso: inferencia de kcal por imagem. Nao mede macros nem massa por item.')
        return 0 if result['status']=='ok' else 1
    except (CheckpointUnavailable, CheckpointMismatch) as exc:
        print('B6.2 BLOQUEADA: '+str(exc),file=sys.stderr)
        return 2
    except Exception as exc:
        print('B6.2 ERRO: '+f'{type(exc).__name__}: {exc}',file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())

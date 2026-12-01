"""Run J3 with authentic B/F4 and A/A5 trained checkpoints.

Example (run from project folder):
 python examples/run_j3_a5_real.py --root /path/to/exp \
   --image imagens/ext_20261128_701.jpg --image-id ext_20261128_701 \
   --f4 /path/to/nutrition5k_phase4_artifacts.zip --a3 /path/to/best.pt

The first run does NOT claim any food/mass was confirmed. Review separately.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

PROJECT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(PROJECT), str(PROJECT/'dependencies/C_IMAGE')]
from c_image import prepare_c_image
from src.a_validator import make_j2_seg_validator
from src.b4_bridge import B4Bridge
from src.b6_orchestrator import B6Coordinator
from src.c_global_f4 import F4GlobalPredictor
from src.j3_a5_real import A5RealSegmenter, J3A5Workflow


def main(argv=None):
    ap=argparse.ArgumentParser(description='J3 real A5+F4 inference (no automatic grams)')
    ap.add_argument('--root',required=True,type=Path)
    ap.add_argument('--image',required=True,help='Input path relative to --root')
    ap.add_argument('--image-id',required=True)
    ap.add_argument('--f4',required=True,type=Path,help='Verified F4 checkpoint ZIP or .pt')
    ap.add_argument('--a3',required=True,type=Path,help='A3 checkpoint best.pt (or uploaded best.pt.zip)')
    ap.add_argument('--a5-dir',type=Path,default=PROJECT/'dependencies/A5')
    args=ap.parse_args(argv)
    import torch
    torch.set_num_threads(2)
    root=args.root.resolve()
    b4=B4Bridge.load(PROJECT/'dependencies/B4')
    validator=make_j2_seg_validator(PROJECT/'dependencies/A_J2/codigo',
                                    PROJECT/'fixtures/j2/label_map/fs103-v0.1.csv')
    coordinator=B6Coordinator(experiment_root=root, prepare_c_image=prepare_c_image,
                              b4_backend=b4,validate_c_seg=validator)
    global_pred=F4GlobalPredictor(experiment_root=root,checkpoint=args.f4,device='cpu')
    segmenter=A5RealSegmenter(experiment_root=root,checkpoint=args.a3,
                              a5_dir=args.a5_dir,
                              label_map_csv=PROJECT/'fixtures/j2/label_map/fs103-v0.1.csv')
    workflow=J3A5Workflow(coordinator,global_pred,segmenter)
    data=workflow.run(image_path=args.image,image_id=args.image_id,source='external')
    target=workflow.save(data,experiment_root=root,
                         output_rel=f'results/J3/{args.image_id}/integracao.json')
    cseg=data['detailed']['c_seg'] or {}
    print(json.dumps({
        'image_id':args.image_id,'rapid_status':data['rapid']['status'],
        'cnn_kcal':(data['rapid']['c_global'] or {}).get('predicted_total_kcal'),
        'seg_status':cseg.get('status'),
        'n_groups':len(cseg.get('groups',[])),
        'n_review':sum(g['needs_review'] for g in cseg.get('groups',[])),
        'detailed_status':data['detailed']['status'],
        'mask_path':cseg.get('mask_path'),
        'output_json':str(target),
    },ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()

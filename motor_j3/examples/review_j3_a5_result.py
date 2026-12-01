"""Apply *actual human* C-REVIEW choices to a completed J3 A5 result.

Run AFTER run_j3_a5_real.py, with user-supplied choices JSON list. The
segmenter is NOT rerun and the original integration JSON is never overwritten.
"""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT))
from src.b4_bridge import B4Bridge
from src.j3_a5_real import A5_MODEL_VERSION


def main(argv=None):
    p=argparse.ArgumentParser(description='J3: C-REVIEW / TACO with human-confirmed choices')
    p.add_argument('--root',required=True,type=Path)
    p.add_argument('--result',required=True,help='integracao.json relative to --root')
    p.add_argument('--choices',required=True,type=Path,help='Confirmed list in JSON')
    p.add_argument('--excluded',type=Path,help='Optional JSON list of excluded model groups')
    p.add_argument('--output',default='results/J3/revisao_humana.json')
    args=p.parse_args(argv)
    root=args.root.resolve()
    target=(root/args.result).resolve()
    out=(root/args.output).resolve()
    if not target.is_relative_to(root) or not out.is_relative_to(root):
        raise ValueError('Paths must remain inside experiment root')
    if out==target or out.exists():
        raise ValueError('Do not overwrite original results or existing review evidence')
    report=json.loads(target.read_text(encoding='utf-8'))
    cseg=report['detailed'].get('c_seg')
    if not cseg or cseg['model_version']!=A5_MODEL_VERSION or cseg['status']!='ok':
        raise ValueError('Requires real, successful A5 segmentation')
    choices=json.loads(args.choices.read_text(encoding='utf-8'))
    excluded=json.loads(args.excluded.read_text(encoding='utf-8')) if args.excluded else None
    bridge=B4Bridge.load(PROJECT/'dependencies/B4')
    review=bridge.create_review(cseg,choices,excluded)
    meal=bridge.calculate_meal(cseg,review,report['rapid']['c_global'])
    evidence={'image_id':report['image_id'],'source_result':args.result,
              'c_review':review,'c_meal':meal,
              'note':'Human choices; no automatic grams. CNN and TACO are independent.'}
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(evidence,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({'image_id':report['image_id'],'meal_status':meal['status'],
                      'total_from_items':meal['total_from_items'],'path':str(out)},
                     ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()

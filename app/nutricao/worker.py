"""Ponte local para o motor congelado em um ambiente Python separado."""
from dataclasses import asdict
from pathlib import Path
import json
import sys

mode, engine_arg, root_arg, image_id, a3, f4 = sys.argv[1:]
engine, root = Path(engine_arg), Path(root_arg)
sys.path[:0] = [str(engine), str(engine/'dependencies/C_IMAGE')]
from PIL import Image, UnidentifiedImageError
from c_image import CImageResult, prepare_c_image
from src.a_validator import make_j2_seg_validator
from src.b4_bridge import B4Bridge
from src.b6_orchestrator import B6Coordinator
from src.c_global_f4 import F4GlobalPredictor
from src.j3_a5_real import A5RealSegmenter


def get(name):
    return json.loads((root/name).read_bytes())


def save(name, value):
    temp = root/(name+'.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    temp.replace(root/name)


labels = engine/'fixtures/j2/label_map/fs103-v0.1.csv'
b4 = B4Bridge.load(engine/'dependencies/B4')
if mode == 'review':
    details = get('detailed.json')
    choices = get('choices.json')
    seg = details['c_seg']
    rapid = get('rapid.json') if (root/'rapid.json').is_file() else {}
    try:
        review = b4.create_review(seg, choices['confirmed'], choices['excluded'])
        meal = b4.calculate_meal(seg, review, rapid.get('c_global'))
    except ValueError:
        sys.exit(22)
    save('meal.json', meal)
else:
    import torch

    torch.set_num_threads(2)
    coordinator = B6Coordinator(experiment_root=root, prepare_c_image=prepare_c_image,
        b4_backend=b4, validate_c_seg=make_j2_seg_validator(engine/'dependencies/A_J2/codigo',labels))
    if (root/'prepared.json').is_file():
        prepared = CImageResult(**get('prepared.json'))
    else:
        try:
            with Image.open(root/'entrada') as photo:
                if photo.format not in {'JPEG', 'PNG'} or photo.width * photo.height > 16_000_000:
                    sys.exit(21)
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            sys.exit(21)
        prepared = coordinator.prepare(image_path='entrada', image_id=image_id)
        if not prepared.readable:
            sys.exit(21)
        save('prepared.json', asdict(prepared))
    if mode == 'rapid':
        predictor = F4GlobalPredictor(experiment_root=root, checkpoint=f4, device='cpu')
        save('rapid.json',coordinator.rapid(prepared,predictor))
    elif mode == 'segment':
        segmenter = A5RealSegmenter(experiment_root=root, checkpoint=a3,
            a5_dir=engine/'dependencies/A5',label_map_csv=labels)
        save('detailed.json',coordinator.detailed(prepared,segmenter=segmenter))
    else:
        raise ValueError('Modo J3 inválido.')

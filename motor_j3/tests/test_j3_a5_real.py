"""Tests for J3 real A5 adapter; use provided checkpoint via env A3_CHECKPOINT.

No training, no third-party photos and no fabricated nutritional confirmation.
"""
from __future__ import annotations
import os, shutil, json
from pathlib import Path

import pytest
from PIL import Image

from src.j3_a5_real import (
    A5RealSegmenter, J3A5Workflow, A3_MODEL_SHA256, A5_MODEL_VERSION, _check
)
from src.b4_bridge import B4Bridge
from src.a_validator import make_j2_seg_validator
from src.b6_orchestrator import B6Coordinator

PROJECT=Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(PROJECT / 'dependencies/C_IMAGE'))
A5=PROJECT/'dependencies/A5'
LABELS=PROJECT/'fixtures/j2/label_map/fs103-v0.1.csv'


def _checkpoint():
    p=os.environ.get('A3_CHECKPOINT','')
    if not p: pytest.skip('A3_CHECKPOINT not supplied: tests of external trained checkpoint skipped')
    return Path(p)


def test_original_a5_has_expected_hashes():
    from src.j3_a5_real import A5_EXPORT_SHA256,A5_VALIDATOR_SHA256,A5_CONGEL_SHA256,A5_LABELS_SHA256
    assert _check(A5/'codigo/cseg_export.py',A5_EXPORT_SHA256).is_file()
    assert _check(A5/'codigo/validar_cseg.py',A5_VALIDATOR_SHA256).is_file()
    assert _check(A5/'congelamento/congelamento.json',A5_CONGEL_SHA256).is_file()
    assert _check(LABELS,A5_LABELS_SHA256).is_file()


def test_checkpoint_exact_hash():
    assert _check(_checkpoint(),A3_MODEL_SHA256).is_file()


def test_modified_checkpoint_rejected(tmp_path):
    p=tmp_path/'bad.pt';p.write_bytes(b'wrong checkpoint')
    with pytest.raises(ValueError,match='SHA-256'):
        A5RealSegmenter(experiment_root=tmp_path,checkpoint=p,a5_dir=A5,label_map_csv=LABELS)


def test_modified_congelamento_rejected(tmp_path):
    fake=tmp_path/'A5'
    (fake/'codigo').mkdir(parents=True)
    (fake/'congelamento').mkdir()
    for name in ('cseg_export.py','validar_cseg.py'):
        shutil.copy2(A5/'codigo'/name,fake/'codigo'/name)
    conf=json.loads((A5/'congelamento/congelamento.json').read_text())
    conf['tau_score_baixo']=0.80
    (fake/'congelamento/congelamento.json').write_text(json.dumps(conf))
    with pytest.raises(ValueError,match='SHA-256'):
        A5RealSegmenter(experiment_root=tmp_path,checkpoint=_checkpoint(),a5_dir=fake,label_map_csv=LABELS)


def test_exporter_freeze_loaded(tmp_path):
    s=A5RealSegmenter(experiment_root=tmp_path,checkpoint=_checkpoint(),a5_dir=A5,label_map_csv=LABELS)
    assert s.model_version==A5_MODEL_VERSION
    assert s.congel['tau_score_baixo']==.63
    assert 47 in s.congel['classes_fracas']
    assert len(s.congel['classes_fracas'])==61
    assert s.exporter.motivos_revisao(47,'selecionada',0.99,s.congel)==['classe_fraca']
    assert s.exporter.motivos_revisao(84,'selecionada',0.62,s.congel)==['score_baixo']
    assert s.exporter.motivos_revisao(84,'selecionada',0.63,s.congel)==[]


def test_real_seg_contract_and_no_fake_meal(tmp_path):
    from c_image import prepare_c_image
    from src.c_global_f4 import F4GlobalPredictor
    # Uniform texture tests software plumbing, NOT classifier accuracy.
    import torch
    torch.set_num_threads(2)
    folder=tmp_path/'imagens'; folder.mkdir()
    name='ext_20261128_901'
    Image.new('RGB',(128,112),(130,119,78)).save(folder/f'{name}.jpg')
    b4=B4Bridge.load(PROJECT/'dependencies/B4')
    validator=make_j2_seg_validator(PROJECT/'dependencies/A_J2/codigo',LABELS)
    coord=B6Coordinator(experiment_root=tmp_path,prepare_c_image=prepare_c_image,
                        b4_backend=b4,validate_c_seg=validator)
    seg=A5RealSegmenter(experiment_root=tmp_path,checkpoint=_checkpoint(),a5_dir=A5,label_map_csv=LABELS)
    result=J3A5Workflow(coord,None,seg).run(image_path=f'imagens/{name}.jpg',image_id=name)
    assert result['validation_scope']=='a5_real_checkpoint_sha_verified'
    assert result['detailed']['status'] in ('needs_review','partial')
    cs=result['detailed']['c_seg']
    assert cs['status'] in ('ok','no_food')
    assert cs['contract_version']=='C-SEG-v0.1'
    assert cs['label_map_version']=='fs103-v0.1'
    assert cs['model_version']==A5_MODEL_VERSION
    assert not validator(cs,tmp_path,result['c_image'])
    assert result['detailed']['c_meal']['total_from_items'] is None
    with Image.open(tmp_path/cs['mask_path']) as mk:
        assert mk.mode=='L' and mk.size==(128,112)
    with pytest.raises(FileExistsError):
        seg(result['c_image'])


def test_invalid_image_does_not_generate_segmentation(tmp_path):
    from c_image import prepare_c_image
    folder=tmp_path/'imagens'; folder.mkdir()
    name='ext_20261128_902'
    (folder/f'{name}.jpg').write_bytes(b'corrupted')
    b4=B4Bridge.load(PROJECT/'dependencies/B4')
    validator=make_j2_seg_validator(PROJECT/'dependencies/A_J2/codigo',LABELS)
    coord=B6Coordinator(experiment_root=tmp_path,prepare_c_image=prepare_c_image,
                        b4_backend=b4,validate_c_seg=validator)
    # No model required: unreadable input short-circuits before segmenter.
    result=J3A5Workflow(coord,None,lambda _: (_ for _ in ()).throw(AssertionError('must not run'))).run(
        image_path=f'imagens/{name}.jpg',image_id=name)
    assert result['rapid']['status']=='invalid_image'
    assert result['detailed']['status']=='invalid_image'
    assert result['c_image']['width_px'] is None
    assert not list(tmp_path.rglob('*_mask.png'))

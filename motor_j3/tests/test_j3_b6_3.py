"""J3/B6.3 structural tests. None measures food recognition accuracy."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import shutil
import sys

import pytest
import torch
from torch import nn
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'dependencies/C_IMAGE'))

from c_image import prepare_c_image
from src.a_validator import make_j2_seg_validator
from src.b4_bridge import B4Bridge
from src.b6_orchestrator import B6Coordinator
from src.j3_seg_adapter import (
    AExportSegmenter, A3CheckpointUnavailable, A3CheckpointMismatch,
    AContractSourceMismatch, A_EXPORT_SHA256, A_VALIDATOR_SHA256,
)
from src.j3_workflow import J3Workflow
from src.c_global_f4 import NormalizedImageMismatch


class FakeSegmenterModel(nn.Module):
    """Tiny logit generator for contract tests, explicitly not a trained model."""
    def __init__(self, class_id=66, no_food=False):
        super().__init__()
        self.class_id = 0 if no_food else class_id
        self.calls = 0

    def forward(self, x):
        self.calls += 1
        logits = torch.full((1, 104, 3, 4), -5.0, dtype=x.dtype, device=x.device)
        logits[:, self.class_id] = 10.0
        return {'out': logits}


def checkpoint_config(root, model, structural_only=True):
    return AExportSegmenter(
        experiment_root=root,
        a_code_dir=ROOT / 'dependencies/A_J2/codigo',
        label_map_csv=ROOT / 'fixtures/j2/label_map/fs103-v0.1.csv',
        model=model, model_version='J3-FAKE-NOT-TRAINED', structural_only=structural_only,
    )


@pytest.fixture(scope='session')
def b4():
    return B4Bridge.load(ROOT / 'dependencies/B4')


@pytest.fixture
def env(tmp_path, b4):
    shutil.copytree(ROOT / 'fixtures/j2/imagens', tmp_path / 'imagens')
    labels = ROOT / 'fixtures/j2/label_map/fs103-v0.1.csv'
    a_code = ROOT / 'dependencies/A_J2/codigo'
    b6 = B6Coordinator(
        experiment_root=tmp_path,
        prepare_c_image=prepare_c_image,
        b4_backend=b4,
        validate_c_seg=make_j2_seg_validator(a_code, labels),
    )
    return b6, tmp_path


def prepare(b6, case):
    iid = f'ext_20261126_{case:03d}'
    return b6.prepare(image_id=iid, image_path=f'imagens/{iid}.jpg')


def fake_global(ci):
    return {'image_id': ci['image_id'], 'predicted_total_kcal': 111.0,
            'model_version': 'TEST_FIXTURE_NOT_F4', 'status': 'ok',
            'source': 'regression_image_global'}


@pytest.mark.parametrize('name,expected',[('cseg_export.py',A_EXPORT_SHA256),('validar_cseg.py',A_VALIDATOR_SHA256)])
def test_a_modules_are_unmodified(name, expected):
    assert sha256((ROOT / 'dependencies/A_J2/codigo' / name).read_bytes()).hexdigest() == expected


def test_j3_makes_mask_and_keeps_original_unchanged(env):
    b6, root = env
    original = root / 'imagens/ext_20261126_001.jpg'
    checksum = sha256(original.read_bytes()).hexdigest()
    model = FakeSegmenterModel()
    seg = checkpoint_config(root, model)
    workflow = J3Workflow(b6, fake_global, seg)
    report = workflow.run(image_id='ext_20261126_001', image_path='imagens/ext_20261126_001.jpg')
    assert report['validation_scope'] == 'structural_random_weights'
    assert report['rapid']['status'] == 'ok'
    assert report['rapid']['c_global']['predicted_total_kcal'] == 111.0
    assert report['detailed']['c_seg']['status'] == 'ok'
    assert report['detailed']['c_meal']['total_from_items'] is None
    assert report['detailed']['status'] == 'needs_review'
    assert report['rapid']['c_image']['image_path'] == report['detailed']['c_image']['image_path']
    assert report['rapid']['c_image']['image_id'] == report['detailed']['c_seg']['image_id']
    mask = root / report['detailed']['c_seg']['mask_path']
    assert mask == root / 'cseg/ext_20261126_001_mask.png'
    with Image.open(mask) as im:
        assert im.format == 'PNG' and im.mode == 'L' and im.size == (640,480)
    assert sha256(original.read_bytes()).hexdigest() == checksum
    assert model.calls == 1


def test_exif_correctness_and_a_output(env):
    b6, root = env
    seg = checkpoint_config(root, FakeSegmenterModel())
    ci = prepare(b6,2)
    assert (ci.metadata['width_px'],ci.metadata['height_px']) == (480,640)
    with Image.open(root / ci.metadata['image_path']) as im:
        assert im.size == (480,640)
        assert im.getexif().get(274) is None
    result=b6.detailed(ci,segmenter=seg)
    assert result['c_seg']['width_px']==480
    assert result['c_seg']['height_px']==640
    assert (root/result['c_seg']['mask_path']).exists()


def test_invalid_image_l1_skips_model(env):
    b6, root=env
    seg_model=FakeSegmenterModel()
    flow=J3Workflow(b6, fake_global, checkpoint_config(root, seg_model))
    result=flow.run(image_id='ext_20261126_004',image_path='imagens/ext_20261126_004.jpg')
    assert result['c_image']['width_px'] is None
    assert result['rapid']['status']==result['detailed']['status']=='invalid_image'
    assert seg_model.calls==0
    assert not (root/'cseg/ext_20261126_004_mask.png').exists()


def test_no_food_state(env):
    b6,root=env
    seg=checkpoint_config(root,FakeSegmenterModel(no_food=True))
    report=J3Workflow(b6, fake_global, seg).run(image_id='ext_20261126_003',image_path='imagens/ext_20261126_003.jpg')
    assert report['detailed']['c_seg']['status']=='no_food'
    assert report['detailed']['status']=='needs_review'
    assert report['detailed']['c_meal']['total_from_items'] is None


def test_only_one_png_and_shared_id(env):
    b6,root=env
    flow=J3Workflow(b6, fake_global, checkpoint_config(root,FakeSegmenterModel()))
    result=flow.run(image_id='ext_20261126_001',image_path='imagens/ext_20261126_001.jpg')
    assert result['image_prepared_once']
    assert len(list((root/'imagens_normalizadas').glob('*.png')))==1
    assert (root/result['c_image']['image_path']).is_file()


def test_random_seg_cannot_accept_human_choices(env):
    b6,root=env
    flow=J3Workflow(b6,None, checkpoint_config(root,FakeSegmenterModel()))
    with pytest.raises(ValueError,match='ALEATORIOS|aleatorios'):
        flow.run(image_id='ext_20261126_001',image_path='imagens/ext_20261126_001.jpg',
                 choices=[{'group_id':'ext_20261126_001_c66','source_record_id':'3','mass_g':100}])
    assert not (root/'imagens_normalizadas').exists()


def test_no_global_still_processes_seg(env):
    b6,root=env
    out=J3Workflow(b6, None, checkpoint_config(root,FakeSegmenterModel())).run(
        image_id='ext_20261126_001',image_path='imagens/ext_20261126_001.jpg')
    assert out['rapid']['status']=='unavailable'
    assert out['detailed']['c_seg']['status']=='ok'
    assert out['detailed']['c_meal']['global_prediction'] is None


def test_global_error_keeps_seg_independent(env):
    b6,root=env
    def bad_global(_): raise RuntimeError('cnn indisponivel')
    out=J3Workflow(b6,bad_global,checkpoint_config(root,FakeSegmenterModel())).run(
        image_id='ext_20261126_001',image_path='imagens/ext_20261126_001.jpg')
    assert out['rapid']['status']=='error'
    assert out['detailed']['c_seg']['status']=='ok'
    assert out['detailed']['c_meal']['global_prediction'] is None


def test_failure_in_seg_does_not_affect_global(env):
    b6,root=env
    class Broken:
        structural_only=True
        def __call__(self,_): raise RuntimeError('seg falhou')
    out=J3Workflow(b6, fake_global, Broken()).run(
        image_id='ext_20261126_001',image_path='imagens/ext_20261126_001.jpg')
    assert out['rapid']['status']=='ok'
    assert out['detailed']['status']=='error'


def test_checkpoint_rejected_without_sha(env,tmp_path):
    _,root=env
    kw=dict(experiment_root=root,a_code_dir=ROOT/'dependencies/A_J2/codigo',
            label_map_csv=ROOT/'fixtures/j2/label_map/fs103-v0.1.csv')
    with pytest.raises(A3CheckpointUnavailable):
        AExportSegmenter.from_verified_a3(checkpoint=tmp_path/'missing.pt',**kw)
    p=tmp_path/'best.pt'; p.write_bytes(b'not the A3 model')
    with pytest.raises(A3CheckpointMismatch):
        AExportSegmenter.from_verified_a3(checkpoint=p,**kw)


def test_reject_modified_exporter(tmp_path,env):
    _,root=env
    code=tmp_path/'code';code.mkdir()
    original=ROOT/'dependencies/A_J2/codigo'
    shutil.copy(original/'validar_cseg.py',code/'validar_cseg.py')
    (code/'cseg_export.py').write_text('altered')
    with pytest.raises(AContractSourceMismatch):
        AExportSegmenter(experiment_root=root,a_code_dir=code,
            label_map_csv=ROOT/'fixtures/j2/label_map/fs103-v0.1.csv',
            model=FakeSegmenterModel(),model_version='test')


def test_prevent_mask_overwrite(env):
    b6,root=env
    ci=prepare(b6,1)
    seg=checkpoint_config(root,FakeSegmenterModel())
    seg(ci.metadata)
    original=(root/'cseg/ext_20261126_001_mask.png').read_bytes()
    with pytest.raises(FileExistsError):
        seg(ci.metadata)
    assert (root/'cseg/ext_20261126_001_mask.png').read_bytes()==original


def test_wrong_image_dimensions_rejected(env):
    b6,root=env
    ci=prepare(b6,1)
    metadata=dict(ci.metadata);metadata['width_px']=3
    seg=checkpoint_config(root,FakeSegmenterModel())
    with pytest.raises(NormalizedImageMismatch):
        seg(metadata)


def test_exif_tag_in_png_rejected(env):
    b6,root=env
    ci=prepare(b6,1)
    p=root/ci.metadata['image_path']
    with Image.open(p) as im:
        exif=Image.Exif();exif[274]=6
        im.save(p,exif=exif)
    with pytest.raises(NormalizedImageMismatch):
        checkpoint_config(root,FakeSegmenterModel())(ci.metadata)


@pytest.mark.parametrize('target',['../escape.json','/tmp/escape.json','C:/x.json'])
def test_result_must_be_saved_inside_root(env,target):
    _,root=env
    with pytest.raises(ValueError):
        J3Workflow.save({'foo':3},experiment_root=root,output_rel=target)


def test_result_writes_strict_json(env):
    _,root=env
    p=J3Workflow.save({'x':42},experiment_root=root,output_rel='results/J3/output.json')
    assert p.is_file()
    assert p.read_text().strip()=='{\n  "x": 42\n}'

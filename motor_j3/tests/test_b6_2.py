"""B6.2 tests. Test-only random weights NEVER represent the F4/B1 trained CNN."""
import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import sys

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'dependencies/C_IMAGE'))
from c_image import prepare_c_image
from src import c_global_f4 as cg
from src.b4_bridge import B4Bridge
from src.b6_orchestrator import B6Coordinator
from src.a_validator import make_j2_seg_validator


def test_missing_checkpoint_blocked(tmp_path):
    with pytest.raises(cg.CheckpointUnavailable, match='ausente'):
        cg.F4GlobalPredictor(experiment_root=tmp_path, checkpoint=tmp_path / 'missing.pt')


def test_wrong_checkpoint_hash_rejected_before_deserializing(tmp_path):
    p = tmp_path / 'fake.pt'
    p.write_bytes(b'fake-torch-checkpoint-untrusted')
    with pytest.raises(cg.CheckpointMismatch, match='SHA-256'):
        cg.F4GlobalPredictor(experiment_root=tmp_path, checkpoint=p)


def test_broken_checkpoint_zip_no_model_loaded(tmp_path):
    z = tmp_path / 'bad.zip'
    with ZipFile(z, 'w') as f:
        f.writestr('unrelated.pt', b'invalid')
    with pytest.raises(cg.CheckpointMismatch, match='best_model_selected.pt'):
        cg.F4GlobalPredictor(experiment_root=tmp_path, checkpoint=z)


def test_tampered_phase4_metadata_rejected(tmp_path):
    z = tmp_path / 'modified.zip'
    with ZipFile(z, 'w') as f:
        f.writestr('checkpoints/best_model_selected.pt', b'fake-data')
        f.writestr('results/selected_model_phase4.json', '{"selected": "other"}')
    with pytest.raises(cg.CheckpointMismatch, match='Evidencia F4 divergente'):
        cg.F4GlobalPredictor(experiment_root=tmp_path, checkpoint=z)


def test_original_b1_parameters_are_frozen():
    assert cg.F4_SELECTED_CKPT_SHA256 == '53d3c6dbfb5b50865e39d46f20c487b1c8e53c049bf7125f162ad551be756624'
    assert cg.RESIZE_SHORT_SIDE == 256
    assert cg.CENTER_CROP == 224
    assert cg.IMAGENET_MEAN == (0.485, 0.456, 0.406)
    assert cg.IMAGENET_STD == (0.229, 0.224, 0.225)


@pytest.mark.parametrize('path', ['../secret.png', '/tmp/evil.png', 'C:/evil.png', 'sub\\evil.png'])
def test_unsafe_paths_are_rejected(tmp_path, path):
    sample = {'image_id':'ext_20261126_102', 'image_path':path,
              'width_px':2,'height_px':2,'source':'external'}
    with pytest.raises(cg.NormalizedImageMismatch):
        cg._resolve_normalized_png(tmp_path, sample)


@pytest.mark.parametrize('width,height', [(0,10),(True,10),(10,-1),(None,None)])
def test_nonpositive_dimensions_blocked(tmp_path,width,height):
    sample = {'image_id':'ext_20261126_102','image_path':'imagens_normalizadas/ext_20261126_102.png',
              'width_px':width,'height_px':height,'source':'external'}
    with pytest.raises(cg.NormalizedImageMismatch):
        cg._resolve_normalized_png(tmp_path,sample)


@pytest.fixture(scope='module')
def fake_checkpoint(tmp_path_factory, monkeypatch_module):
    """Produce test-only, untrained MobileNet weights and pin their SHA for unit tests.

    The production constant is *never* changed on disk; monkeypatch fixture is scoped
    to this test module and rolled back when the test suite exits.
    """
    import torch
    from torch import nn
    from torchvision.models import mobilenet_v3_large
    folder = tmp_path_factory.mktemp('b6_fake_ckpt_TEST_ONLY')
    model = mobilenet_v3_large(weights=None)
    in_features = model.classifier[0].in_features
    model.classifier = nn.Sequential(nn.Dropout(p=.20), nn.Linear(in_features,1))
    with torch.no_grad():
        model.classifier[1].weight.zero_()
        model.classifier[1].bias.fill_(200.)
    ckpt = {'experiment_id': 'f4_00_mse', 'architecture':'mobilenet_v3_large',
            'image_size':224,'train_rows':2341,'val_rows':414,
            'test_evaluated':False,'model_state_dict':model.state_dict()}
    path=folder/'TEST_ONLY_RANDOM_WEIGHTS.pt'
    torch.save(ckpt,path)
    pin=sha256(path.read_bytes()).hexdigest()
    monkeypatch_module.setattr(cg, 'F4_SELECTED_CKPT_SHA256', pin)
    monkeypatch_module.setattr(cg, 'MODEL_VERSION', 'TEST_ONLY_RANDOM_WEIGHTS')
    return path


@pytest.fixture(scope='module')
def monkeypatch_module():
    # Retain monkeypatch across module tests, undo exactly at end.
    from pytest import MonkeyPatch
    patch=MonkeyPatch()
    yield patch
    patch.undo()


@pytest.fixture
def real_adapter(tmp_path, fake_checkpoint):
    # External JPEG gets normalized by approved C-IMAGE v0.1.
    pictures=tmp_path/'imagens'
    pictures.mkdir()
    image_path=pictures/'ext_20261126_102.jpg'
    Image.new('RGB',(320,240),(120,60,20)).save(image_path)
    ci=prepare_c_image(experiment_root=tmp_path, image_path='imagens/ext_20261126_102.jpg',
                       image_id='ext_20261126_102',source='external')
    predictor=cg.F4GlobalPredictor(experiment_root=tmp_path,checkpoint=fake_checkpoint)
    return tmp_path,ci,predictor


def test_genuine_torchvision_inference_path_with_test_only_weights(real_adapter):
    _, ci, predictor = real_adapter
    result=predictor(ci.metadata)
    assert result == {
        'image_id':'ext_20261126_102','predicted_total_kcal':pytest.approx(200.),
        'model_version':'TEST_ONLY_RANDOM_WEIGHTS','status':'ok',
        'source':'regression_image_global',
    }
    assert all(not p.requires_grad for p in predictor.model.parameters())
    assert predictor.model.training is False


def test_model_output_negative_is_unavailable_not_clipped(real_adapter):
    import torch
    _,ci,pred=real_adapter
    with torch.no_grad():
        pred.model.classifier[1].bias.fill_(-2.5)
    got=pred(ci.metadata)
    assert got['status']=='error'
    assert got['predicted_total_kcal'] is None


def test_model_output_nan_is_unavailable(real_adapter):
    import torch
    _,ci,pred=real_adapter
    with torch.no_grad():
        pred.model.classifier[1].bias.fill_(float('nan'))
    got=pred(ci.metadata)
    assert got['status']=='error'
    assert got['predicted_total_kcal'] is None


def test_input_mode_and_dimensions_checked(real_adapter):
    path, ci, pred=real_adapter
    bad=dict(ci.metadata)
    bad['width_px']+=1
    with pytest.raises(cg.NormalizedImageMismatch,match='PNG'):
        pred(bad)
    img=path/bad['image_path']
    Image.new('L',(320,240),0).save(img)
    with pytest.raises(cg.NormalizedImageMismatch,match='PNG'):
        pred(ci.metadata)


def test_invalid_image_no_inference(real_adapter):
    _,ci,pred=real_adapter
    invalid=dict(ci.metadata,width_px=None,height_px=None)
    got=pred(invalid)
    assert got['status']=='invalid_image'
    assert got['predicted_total_kcal'] is None


def test_b6_rapid_with_cglobal_test_model_and_original_b4(real_adapter):
    root, ci, pred=real_adapter
    b4=B4Bridge.load(ROOT/'dependencies/B4')
    validator=make_j2_seg_validator(ROOT/'dependencies/A_J2/codigo',ROOT/'fixtures/j2/label_map/fs103-v0.1.csv')
    app=B6Coordinator(experiment_root=root,prepare_c_image=prepare_c_image,
                      b4_backend=b4,validate_c_seg=validator)
    rapid=app.rapid(ci,pred)
    assert rapid['status']=='ok'
    assert rapid['c_global']['predicted_total_kcal']==pytest.approx(200.)
    assert rapid['c_meal'] is None


def test_nonmatching_checkpoint_metadata_rejected(tmp_path,monkeypatch):
    import torch
    payload = {
        'experiment_id':'wrong_trial','architecture':'mobilenet_v3_large','image_size':224,
        'train_rows':2341,'val_rows':414,'test_evaluated':False,'model_state_dict':{},
    }
    f=tmp_path/'wrong-but-hashed.pt'
    torch.save(payload,f)
    monkeypatch.setattr(cg,'F4_SELECTED_CKPT_SHA256',sha256(f.read_bytes()).hexdigest())
    with pytest.raises(cg.CheckpointMismatch,match='experiment_id'):
        cg.F4GlobalPredictor(experiment_root=tmp_path,checkpoint=f)

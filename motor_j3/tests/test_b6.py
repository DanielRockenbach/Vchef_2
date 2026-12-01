"""Synthetic software checks. Never interpret them as model accuracy."""
import copy
import json
import math
from pathlib import Path
import shutil
import sys

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'dependencies/C_IMAGE'))
from c_image import prepare_c_image
from src.b4_bridge import B4Bridge
from src.b6_orchestrator import B6Coordinator, ContractMismatch, save_internal_result
from src.a_validator import make_j2_seg_validator


@pytest.fixture(scope='session')
def b4():
    return B4Bridge.load(ROOT / 'dependencies/B4')


@pytest.fixture
def env(tmp_path, b4):
    src = ROOT / 'fixtures/j2'
    shutil.copytree(src / 'imagens', tmp_path / 'imagens')
    shutil.copytree(src / 'cseg', tmp_path / 'cseg')
    validator = make_j2_seg_validator(
        ROOT / 'dependencies/A_J2/codigo',
        src / 'label_map/fs103-v0.1.csv',
    )
    app = B6Coordinator(
        experiment_root=tmp_path,
        prepare_c_image=prepare_c_image,
        b4_backend=b4,
        validate_c_seg=validator,
    )
    return app, tmp_path


def prepared(env, i):
    app, _ = env
    image_id = f'ext_20261126_{i:03d}'
    return app.prepare(image_path=f'imagens/{image_id}.jpg', image_id=image_id)


def seg_provider(i, on_call=None):
    cs = json.loads((ROOT / f'fixtures/j2/json/ext_20261126_{i:03d}_C-SEG.json').read_text(encoding='utf8'))
    def run(ci):
        if on_call:
            on_call(ci)
        return copy.deepcopy(cs)
    return run


def global_fixture(ci):
    return {
        'image_id': ci['image_id'],
        'predicted_total_kcal': 250.0,
        'model_version': 'fixture_sintetica_nao_e_modelo_real',
        'status': 'ok', 'source': 'regression_image_global',
    }


def rice_carrot_choices(image_id):
    return [
        {'group_id': image_id + '_c66', 'source_record_id': '3', 'mass_g': 120.0,
         'alimento_confirmado': 'Arroz, tipo 1, cozido',
         'justificativa_revisao': 'Fixture sintética: quantidade hipotética.',
         'synthetic_fixture': True},
        {'group_id': image_id + '_c84', 'source_record_id': '109', 'mass_g': 80.0,
         'alimento_confirmado': 'Cenoura, cozida',
         'justificativa_revisao': 'Fixture sintética: quantidade hipotética.',
         'synthetic_fixture': True},
    ]


def test_001_two_modes_not_summed(env):
    app, root = env
    ci = prepared(env, 1)
    fast = app.rapid(ci, global_fixture)
    assert fast['status'] == 'ok'
    assert fast['c_global']['predicted_total_kcal'] == 250.0
    assert fast['c_meal'] is None
    detail = app.detailed(ci, segmenter=seg_provider(1),
                          choices=rice_carrot_choices(ci.metadata['image_id']),
                          global_prediction=fast['c_global'])
    assert detail['status'] == 'partial'
    assert len(detail['c_review']) == 4
    assert detail['c_meal']['total_from_items']['kcal'] == pytest.approx(177.79960496812765)
    assert detail['c_meal']['global_prediction']['predicted_total_kcal'] == 250.0
    assert detail['c_meal']['total_from_items']['kcal'] != 427.79960496812765
    assert detail['c_meal']['source_catalog_sha256'] == '051dbe7ef764b606fd4ebd8af626fdb1ff11387c02b2a12313b1d0c5f19489a8'
    assert (root / ci.metadata['image_path']).exists()


def test_001_without_mass_never_invents_taco(env):
    app, _ = env
    ci = prepared(env, 1)
    details = app.detailed(ci, segmenter=seg_provider(1), choices=[],
                           global_prediction=global_fixture(ci.metadata))
    assert details['status'] == 'needs_review'
    assert details['c_meal']['total_from_items'] is None
    assert details['c_meal']['global_prediction']['predicted_total_kcal'] == 250.0
    assert all(r['mass_g'] is None for r in details['c_review'])


def test_002_exif_normalized_is_shared_and_mask_matches(env):
    app, root = env
    ci = prepared(env, 2)
    assert (ci.metadata['width_px'], ci.metadata['height_px']) == (480, 640)
    with Image.open(root / ci.metadata['image_path']) as output:
        assert output.format == 'PNG' and output.mode == 'RGB'
        assert output.size == (480, 640) and output.getexif().get(274) is None
    seen = []
    fast = app.rapid(ci, lambda meta: (seen.append(meta['image_path']) or global_fixture(meta)))
    detailed = app.detailed(ci, segmenter=seg_provider(2, lambda meta: seen.append(meta['image_path'])))
    assert seen == [ci.metadata['image_path'], ci.metadata['image_path']]
    assert fast['image_id'] == detailed['image_id']
    assert detailed['c_seg']['width_px'] == 480
    assert detailed['status'] == 'needs_review'


def test_003_no_food_does_not_create_food(env):
    app, _ = env
    ci = prepared(env, 3)
    fast = app.rapid(ci, global_fixture)
    detailed = app.detailed(ci, segmenter=seg_provider(3), global_prediction=fast['c_global'])
    assert fast['status'] == 'ok'
    assert detailed['c_seg']['status'] == 'no_food'
    assert detailed['c_review'] == []
    assert detailed['c_meal']['total_from_items'] is None
    assert detailed['status'] == 'needs_review'


def test_004_invalid_image_l1_skips_models(env):
    app, root = env
    ci = prepared(env, 4)
    assert ci.readable is False
    assert ci.metadata['width_px'] is None and ci.metadata['height_px'] is None
    def should_not_run(*args, **kwargs):
        raise AssertionError('model called on unreadable image')
    fast = app.rapid(ci, should_not_run)
    detailed = app.detailed(ci, segmenter=should_not_run)
    assert fast['status'] == detailed['status'] == 'invalid_image'
    assert fast['c_global'] is None and detailed['c_meal'] is None
    assert not list((root / 'imagens_normalizadas').glob('*004*'))


def test_005_seg_error_is_independent_of_global(env):
    app, _ = env
    ci = prepared(env, 5)
    fast = app.rapid(ci, global_fixture)
    detailed = app.detailed(ci, segmenter=seg_provider(5), global_prediction=fast['c_global'])
    assert fast['status'] == 'ok'
    assert detailed['c_seg']['status'] == 'error'
    assert detailed['c_meal']['status'] == 'error'
    assert detailed['c_meal']['total_from_items'] is None
    assert detailed['c_meal']['global_prediction']['predicted_total_kcal'] == 250.0


@pytest.mark.parametrize('invalid',[-1, float('nan'), float('inf'), None, 'x', True])
def test_invalid_global_kcal_are_unavailable(env, invalid):
    app, _ = env
    ci = prepared(env, 1)
    def bogus(meta):
        prediction = global_fixture(meta)
        prediction['predicted_total_kcal'] = invalid
        return prediction
    result = app.rapid(ci, bogus)
    assert result['status'] == 'error'
    assert result['c_global']['predicted_total_kcal'] is None


def test_global_failure_does_not_prevent_nutrition(env):
    app, _ = env
    ci = prepared(env, 1)
    def failure(_):
        raise RuntimeError('model not loaded')
    fast = app.rapid(ci, failure)
    detailed = app.detailed(ci, segmenter=seg_provider(1),
                            choices=rice_carrot_choices(ci.metadata['image_id']))
    assert fast['status'] == 'error'
    assert detailed['c_meal']['total_from_items']['kcal'] == pytest.approx(177.79960496812765)


def test_segmenter_failure_does_not_change_prior_fast(env):
    app, _ = env
    ci = prepared(env, 1)
    fast = app.rapid(ci, global_fixture)
    def failure(_):
        raise RuntimeError('segmenter missing')
    detailed = app.detailed(ci, segmenter=failure, global_prediction=fast['c_global'])
    assert detailed['status'] == 'error' and detailed['c_meal'] is None
    assert fast['status'] == 'ok'


def test_missing_models_never_create_fictitious_data(env):
    app, _ = env
    ci = prepared(env, 1)
    fast = app.rapid(ci)
    detailed = app.detailed(ci, segmenter=None)
    assert fast['status'] == detailed['status'] == 'unavailable'
    assert fast['c_global'] is None and detailed['c_seg'] is None


def test_id_mismatch_in_global_is_contract_violation(env):
    app, _ = env
    ci = prepared(env, 1)
    def wrong(meta):
        pred = global_fixture(meta)
        pred['image_id'] = 'ext_20261126_099'
        return pred
    with pytest.raises(ContractMismatch, match='C-GLOBAL'):
        app.rapid(ci, wrong)


def test_id_mismatch_in_seg_is_contract_violation(env):
    app, _ = env
    ci = prepared(env, 1)
    def wrong(meta):
        result = seg_provider(1)(meta)
        result['image_id'] = 'ext_20261126_099'
        return result
    with pytest.raises(ContractMismatch, match='image_id'):
        app.detailed(ci, segmenter=wrong)


def test_mismatched_mask_dimensions_rejected_by_a_validator(env):
    app, _ = env
    ci = prepared(env, 1)
    def wrong(meta):
        result = seg_provider(1)(meta)
        result['groups'][0]['pixel_count'] += 1
        return result
    with pytest.raises(ContractMismatch, match='C-SEG recusado'):
        app.detailed(ci, segmenter=wrong)


@pytest.mark.parametrize('mass',[0, -1, None, 'texto', float('inf'), float('nan')])
def test_invalid_mass_rejected_by_original_b4(env, mass):
    app, _ = env
    ci = prepared(env, 1)
    choices = rice_carrot_choices(ci.metadata['image_id'])
    choices[0]['mass_g'] = mass
    with pytest.raises(ContractMismatch, match="Massa inv"):
        app.detailed(ci, segmenter=seg_provider(1), choices=choices)


def test_duplicate_group_choice_rejected_by_original_b4(env):
    app, _ = env
    ci = prepared(env, 1)
    choices = rice_carrot_choices(ci.metadata['image_id'])
    choices.append(choices[0].copy())
    with pytest.raises(ContractMismatch, match='repetido'):
        app.detailed(ci, segmenter=seg_provider(1), choices=choices)


def test_no_unapproved_manual_selection_on_no_food(env):
    app, _ = env
    ci = prepared(env, 3)
    with pytest.raises(ContractMismatch, match='sem grupos validos'):
        app.detailed(ci, segmenter=seg_provider(3), choices=[{'group_id':'manual_extra'}])


def test_saving_internal_result_does_not_change_c_contract(env):
    app, root = env
    ci = prepared(env, 1)
    out = app.rapid(ci, global_fixture)
    p = save_internal_result(out, root / 'results/b6_fast.json')
    loaded = json.loads(p.read_text(encoding='utf8'))
    assert set(ci.metadata) == {'image_id','image_path','width_px','height_px','source'}
    assert loaded['c_image'] == ci.metadata
    assert loaded['mode'] == 'rapid'

@pytest.mark.parametrize('number', [1,2,3,5])
def test_normalized_png_preserves_original_pixels_and_is_not_gray_placeholder(env, number):
    from PIL import ImageOps
    app, root = env
    ci = prepared(env, number)
    original = root / f'imagens/ext_20261126_{number:03d}.jpg'
    normalized = root / ci.metadata['image_path']
    with Image.open(original) as input_image:
        expected = ImageOps.exif_transpose(input_image).convert('RGB')
        expected.load()
    with Image.open(normalized) as output_image:
        assert output_image.format == 'PNG'
        assert output_image.mode == 'RGB'
        assert output_image.size == expected.size
        assert output_image.tobytes() == expected.tobytes()
        import numpy as np
        assert np.unique(np.asarray(output_image).reshape(-1, 3), axis=0).shape[0] > 1

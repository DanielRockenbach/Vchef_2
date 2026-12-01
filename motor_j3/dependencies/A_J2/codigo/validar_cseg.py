"""Validador de C-IMAGE + C-SEG v0.1 (Integrante A). Nao precisa de torch.

Usa as mesmas regras do `validar_cseg` da B4 do Integrante B (lidas no pacote de alinhamento de 26/11/2026),
mais as verificacoes de imagem:
- a mascara e as dimensoes do C-SEG batem com a imagem DEPOIS do exif_transpose (D7);
- o C-SEG e o C-IMAGE tem o mesmo image_id e as mesmas dimensoes.

Unica divergencia proposital com a B4 (lacuna L1, a decidir na ata do J2): em `invalid_image`,
width_px e height_px podem ser null quando o arquivo e ilegivel.

Uso:  python validar_cseg.py <pasta_pacote> [<label_map.csv>]
      Le <pasta_pacote>/casos.csv (colunas image_id, c_image, c_seg) e imprime um relatorio por caso.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from cseg_export import (CONTRATO, LABEL_MAP_VERSION, MOTIVO_POR_DEMO, N_CLASSES, RE_IMAGE_ID,
                         ImagemInvalida, carregar_label_map, ler_imagem)

MOTIVOS_DINAMICOS = {'score_baixo', 'classe_fraca'}
STATUS = {'ok', 'no_food', 'invalid_image', 'error'}


def _int_pos(v):
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def _rel_ok(p):
    return isinstance(p, str) and p and not Path(p).is_absolute() and '..' not in Path(p).parts


def validar_cimage(ci: dict, raiz) -> list:
    e = []
    for k in ('image_id', 'image_path', 'width_px', 'height_px', 'source'):
        if k not in ci:
            e.append(f'C-IMAGE sem o campo {k}')
    if e:
        return e
    if not isinstance(ci['image_id'], str) or not RE_IMAGE_ID.match(ci['image_id']):
        e.append('C-IMAGE: image_id fora do padrao do J0')
    if ci['source'] not in ('dataset', 'external'):
        e.append('C-IMAGE: source deve ser dataset ou external')
    if not _rel_ok(ci['image_path']):
        e.append('C-IMAGE: image_path deve ser relativo e ficar dentro da pasta')
        return e
    try:
        w, h = ler_imagem(Path(raiz) / ci['image_path']).size
        if (ci['width_px'], ci['height_px']) != (w, h):
            e.append(f"C-IMAGE: dimensoes {ci['width_px']}x{ci['height_px']} != imagem apos EXIF {w}x{h}")
    except ImagemInvalida:
        if ci['width_px'] is not None or ci['height_px'] is not None:
            e.append('C-IMAGE: imagem ilegivel deveria ter dimensoes nulas')
    return e


def validar_cseg(cs: dict, raiz, label_map: dict, ci: dict | None = None) -> list:
    e = []
    if cs.get('contract_version') != CONTRATO or cs.get('label_map_version') != LABEL_MAP_VERSION:
        return ['versao do contrato ou do label map diferente do J1']
    if not isinstance(cs.get('image_id'), str) or not RE_IMAGE_ID.match(cs['image_id']):
        e.append('image_id ausente ou fora do padrao')
    if not isinstance(cs.get('model_version'), str) or not cs['model_version'].strip():
        e.append('model_version ausente')
    status = cs.get('status')
    if status not in STATUS:
        return e + ['status invalido']
    grupos = cs.get('groups')
    if not isinstance(grupos, list):
        return e + ['groups precisa ser lista']
    w, h = cs.get('width_px'), cs.get('height_px')
    if status == 'invalid_image':
        if not ((w is None and h is None) or (_int_pos(w) and _int_pos(h))):
            e.append('invalid_image: dimensoes devem ser inteiros positivos ou ambas null (L1)')
    elif not (_int_pos(w) and _int_pos(h)):
        e.append('dimensoes invalidas no C-SEG')
    if ci is not None:
        if ci.get('image_id') != cs.get('image_id'):
            e.append('image_id do C-SEG difere do C-IMAGE')
        if (ci.get('width_px'), ci.get('height_px')) != (w, h):
            e.append('dimensoes do C-SEG diferem do C-IMAGE')
    if status in ('invalid_image', 'error'):
        if cs.get('mask_path') is not None or grupos:
            e.append('falha nao deve ter mascara nem grupos')
        if not isinstance(cs.get('error_message'), str) or not cs['error_message'].strip():
            e.append('falha sem error_message')
        return e
    if cs.get('error_message') is not None:
        e.append('error_message deve ser null em ok/no_food')
    if not _rel_ok(cs.get('mask_path')):
        return e + ['mask_path obrigatorio, relativo e dentro da pasta em ok/no_food']
    with Image.open(Path(raiz) / cs['mask_path']) as im:
        if im.format != 'PNG' or im.mode != 'L' or im.size != (w, h):
            return e + [f'mascara deve ser PNG L {w}x{h}; veio {im.format} {im.mode} {im.size}']
        mask = np.asarray(im)
    if ci is not None:
        try:
            if ler_imagem(Path(raiz) / ci['image_path']).size != mask.shape[::-1]:
                e.append('mascara nao tem o tamanho da imagem apos EXIF')
        except ImagemInvalida:
            e.append('status ok/no_food com imagem ilegivel')
    if int(mask.max()) >= N_CLASSES:
        e.append('mascara com ID fora de 0..103')
    presentes = set(map(int, np.unique(mask))) - {0}
    if status == 'no_food' and (grupos or presentes):
        e.append('no_food exige mascara so de fundo e groups=[]')
    if status == 'ok' and not grupos:
        e.append('ok exige pelo menos um grupo')
    vistos = set()
    for g in grupos:
        cid = g.get('class_id')
        if not isinstance(cid, int) or isinstance(cid, bool) or cid not in label_map or cid == 0:
            e.append(f'class_id invalido: {cid!r}')
            continue
        pre = f'grupo c{cid}: '
        if cid in vistos:
            e.append(pre + 'classe repetida')
        vistos.add(cid)
        info = label_map[cid]
        if g.get('group_id') != f"{cs['image_id']}_c{cid}":
            e.append(pre + 'group_id incompativel')
        if g.get('class_name') != info['class_name']:
            e.append(pre + 'class_name diferente do label map')
        if g.get('demo_status') != info['demo_status']:
            e.append(pre + 'demo_status diferente do label map')
        ys, xs = np.nonzero(mask == cid)
        if g.get('pixel_count') != int(xs.size):
            e.append(pre + 'pixel_count incorreto')
        if xs.size and list(g.get('bbox_xyxy') or []) != [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]:
            e.append(pre + 'bbox_xyxy incorreto (maximos exclusivos)')
        fr = g.get('area_fraction')
        if isinstance(fr, bool) or not isinstance(fr, (int, float)) or not math.isfinite(fr) or abs(fr - xs.size / mask.size) > 1e-6:
            e.append(pre + 'area_fraction incorreta')
        sc = g.get('score')
        if sc is not None and (isinstance(sc, bool) or not isinstance(sc, (int, float)) or not math.isfinite(sc) or not 0 <= sc <= 1):
            e.append(pre + 'score fora de [0, 1] ou nao finito')
        mot = g.get('review_reasons')
        if not isinstance(mot, list) or not all(isinstance(m, str) for m in mot) or len(set(mot)) != len(mot):
            e.append(pre + 'review_reasons deve ser lista de textos sem repeticao')
            continue
        obrig = MOTIVO_POR_DEMO.get(info['demo_status'])
        if (obrig and obrig not in mot) or not set(mot) <= (MOTIVOS_DINAMICOS | ({obrig} if obrig else set())):
            e.append(pre + 'review_reasons incompativel com a classe')
        if g.get('needs_review') is not bool(mot):
            e.append(pre + 'needs_review incompativel com review_reasons')
    if presentes != vistos:
        e.append(f'classes na mascara sem grupo ou grupo sem pixels: {sorted(presentes ^ vistos)}')
    return e


def validar_pacote(pasta, label_map_csv) -> bool:
    pasta = Path(pasta)
    lm = carregar_label_map(label_map_csv)
    ok_geral = True
    with open(pasta / 'casos.csv', encoding='utf-8', newline='') as f:
        casos = list(csv.DictReader(f))
    for c in casos:
        ci = json.loads((pasta / c['c_image']).read_text(encoding='utf-8'))
        cs = json.loads((pasta / c['c_seg']).read_text(encoding='utf-8'))
        erros = validar_cimage(ci, pasta) + validar_cseg(cs, pasta, lm, ci)
        ok_geral &= not erros
        print(f"{c['image_id']:<20} {cs.get('status', '?'):<14} {'OK' if not erros else 'FALHOU'}")
        for x in erros:
            print('    -', x)
    print('PACOTE VALIDO' if ok_geral else 'PACOTE COM ERROS')
    return ok_geral


if __name__ == '__main__':
    pasta = Path(sys.argv[1])
    lm = sys.argv[2] if len(sys.argv) > 2 else pasta / 'label_map' / 'fs103-v0.1.csv'
    sys.exit(0 if validar_pacote(pasta, lm) else 1)

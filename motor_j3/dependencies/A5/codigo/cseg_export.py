"""Exportador C-IMAGE -> C-SEG v0.1 (Integrante A). A5 minima (J2) e A5 definitiva (limiares da A4).

Contrato: shared/contracts/C-SEG_v0.1.md (sha 62664a44...) e label map shared/label_maps/fs103-v0.1.csv (sha 6f89233c...).

Duas formas de uso:
- sem modelo: `cseg_de_mascara` monta o C-SEG a partir de uma mascara de rotulos. E o que gera os casos
  sinteticos do J2 e e o mesmo nucleo usado na inferencia.
- com modelo: `carregar_modelo` + `exportar` rodam a DeepLabV3-MobileNetV3 da A3 em CPU ou GPU.
  So esse caminho precisa de torch/torchvision.

Regras implementadas:
- EXIF (D7): toda imagem passa por ImageOps.exif_transpose antes de medir dimensoes ou inferir.
- Mascara PNG modo L, 8 bits, com as dimensoes da imagem ja girada. IDs de 0 a 103; 255 nunca e produzido.
- Inferencia com lado menor de 512 px. Os logits sao ampliados de forma bilinear (align_corners=False) ate o
  tamanho original e so depois vem o argmax. A ampliacao e feita em faixas de linhas, com resultado identico
  a ampliacao inteira, para nao estourar memoria em foto de celular.
- Grupos: um por classe presente (fundo nunca gera grupo), sem descartar regioes pequenas (J0).
  group_id = <image_id>_c<id>.
- score: media do softmax da classe nos pixels do grupo; nulo sem modelo. Nao calibrado.
- needs_review: motivos obrigatorios pelo demo_status, mais os motivos dinamicos da A4 quando o congelamento
  (results/A4/congelamento.json) e passado em `limiares`:
    score_baixo  -> score < tau (0,63); score nulo nunca aciona;
    classe_fraca -> class_id na lista congelada (61 classes: IoU < 0,20 na val_interna, sem validacao ou com
                    menos de 5 imagens nela). Leitura a registrar na ata do J3 (plano A5, decisao 1).
  Sem `limiares` (casos sinteticos do J2), os dois motivos dinamicos ficam desligados.
- Com congelamento, carregar_modelo recusa checkpoint com SHA-256 diferente do congelado.
- status: ok / no_food / invalid_image / error. Falha nunca vira no_food.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

CONTRATO = 'C-SEG-v0.1'
LABEL_MAP_VERSION = 'fs103-v0.1'
N_CLASSES = 104
MOTIVO_POR_DEMO = {'condicional': 'classe_condicional', 'nao_selecionada': 'classe_nao_selecionada',
                   'residual_revisao': 'classe_residual'}
RE_IMAGE_ID = re.compile(r'^(ds_[a-z0-9-]+_[a-z0-9-]+_[a-z0-9-]+|ext_\d{8}_\d{3})$')
MEDIA = np.array([0.485, 0.456, 0.406], dtype=np.float32)
DESVIO = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class ImagemInvalida(Exception):
    """Arquivo ilegivel, sem 3 canais apos conversao, ou com dimensao nula."""


# ---------------------------------------------------------------- label map
def carregar_label_map(caminho_csv) -> dict:
    """{class_id: {'class_name': nome bruto, 'demo_status': ...}} do fs103-v0.1 congelado."""
    import csv
    with open(caminho_csv, encoding='utf-8-sig', newline='') as f:
        linhas = list(csv.DictReader(f))
    lm = {int(r['class_id']): {'class_name': r['class_name_raw'], 'demo_status': r['demo_status']} for r in linhas}
    assert sorted(lm) == list(range(N_CLASSES)), 'label map precisa ter os IDs 0..103'
    assert {r['label_map_version'] for r in linhas} == {LABEL_MAP_VERSION}
    return lm


# ---------------------------------------------------------------- congelamento da A4
def carregar_congelamento(caminho_json) -> dict:
    """Le results/A4/congelamento.json, confere a assinatura e devolve os limiares usados pelo exportador:
    {'model_version', 'checkpoint_sha256', 'tau_score_baixo', 'classes_fracas' (frozenset), 'assinatura'}."""
    import hashlib
    c = json.loads(Path(caminho_json).read_text(encoding='utf-8'))
    corpo = {k: v for k, v in c.items() if k not in ('assinatura', 'data_utc')}
    sha = hashlib.sha256(json.dumps(corpo, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
    assert sha == c['assinatura'], 'congelamento alterado: a assinatura nao confere'
    assert c['label_map_version'] == LABEL_MAP_VERSION, 'congelamento de outro label map'
    assert c['fumaca'] is False, 'congelamento do modo fumaca nao serve para a A5'
    tau = c['tau_score_baixo']
    assert isinstance(tau, (int, float)) and 0 < tau < 1
    fracas = frozenset(int(x) for x in c['classes_fracas'])
    assert all(0 < x < N_CLASSES for x in fracas)
    return {'model_version': c['model_version'], 'checkpoint_sha256': c['checkpoint_sha256'],
            'tau_score_baixo': float(tau), 'classes_fracas': fracas, 'assinatura': c['assinatura']}


def motivos_revisao(class_id: int, demo_status: str, score, limiares: dict | None) -> list:
    """Motivos de needs_review na ordem: obrigatorio pelo demo_status, score_baixo, classe_fraca."""
    motivos = [MOTIVO_POR_DEMO[demo_status]] if demo_status in MOTIVO_POR_DEMO else []
    if limiares is not None:
        if score is not None and score < limiares['tau_score_baixo']:
            motivos.append('score_baixo')
        if class_id in limiares['classes_fracas']:
            motivos.append('classe_fraca')
    return motivos


# ---------------------------------------------------------------- imagem e C-IMAGE
def ler_imagem(caminho) -> Image.Image:
    """Le a imagem, aplica exif_transpose (D7) e devolve RGB. Levanta ImagemInvalida se nao der."""
    try:
        with Image.open(caminho) as im:
            im.load()
            im = ImageOps.exif_transpose(im)
            if im.mode not in ('RGB', 'L', 'P', 'RGBA', 'LA', 'I;16', 'I', 'CMYK', 'YCbCr'):
                raise ImagemInvalida(f'modo de cor nao suportado: {im.mode}')
            rgb = im.convert('RGB')
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as e:
        raise ImagemInvalida(f'arquivo ilegivel: {type(e).__name__}: {e}') from e
    if rgb.width == 0 or rgb.height == 0:
        raise ImagemInvalida('dimensao nula')
    return rgb


def cimage(image_id: str, image_path_rel: str, raiz, source='external', **extras) -> dict:
    """C-IMAGE (arquitetura §6). Dimensoes depois do exif_transpose; nulas se a imagem for ilegivel.
    Campos extras (por exemplo synthetic_fixture) sao opcionais; ver lacuna L3 do J2."""
    assert RE_IMAGE_ID.match(image_id), f'image_id fora do padrao J0: {image_id}'
    assert source in ('dataset', 'external')
    try:
        w, h = ler_imagem(Path(raiz) / image_path_rel).size
    except ImagemInvalida:
        w = h = None
    return {'image_id': image_id, 'image_path': image_path_rel, 'width_px': w, 'height_px': h,
            'source': source, **extras}


# ---------------------------------------------------------------- nucleo: mascara -> grupos
def grupos_da_mascara(mask: np.ndarray, image_id: str, label_map: dict, scores: dict | None = None,
                      limiares: dict | None = None) -> list:
    """Um grupo por classe presente (exceto 0), em ordem crescente de class_id."""
    assert mask.dtype == np.uint8 and mask.ndim == 2
    ids = np.unique(mask)
    assert ids.max() < N_CLASSES, f'ID fora de 0..103 na mascara: {ids.max()}'
    total = mask.size
    grupos = []
    for cid in (int(c) for c in ids if c != 0):
        ys, xs = np.nonzero(mask == cid)
        info = label_map[cid]
        score = None if scores is None or scores.get(cid) is None else float(scores[cid])
        motivos = motivos_revisao(cid, info['demo_status'], score, limiares)
        grupos.append({
            'group_id': f'{image_id}_c{cid}', 'class_id': cid, 'class_name': info['class_name'],
            'pixel_count': int(xs.size), 'area_fraction': float(xs.size / total),
            'bbox_xyxy': [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1],
            'score': score, 'demo_status': info['demo_status'],
            'needs_review': bool(motivos), 'review_reasons': motivos,
        })
    return grupos


def cseg_de_mascara(mask: np.ndarray, image_id: str, model_version: str, label_map: dict, raiz,
                    mask_path_rel: str, scores: dict | None = None, limiares: dict | None = None) -> dict:
    """Grava a mascara PNG L e devolve o C-SEG ok ou no_food."""
    destino = Path(raiz) / mask_path_rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(mask, mode='L').save(destino, format='PNG')
    grupos = grupos_da_mascara(mask, image_id, label_map, scores, limiares)
    h, w = mask.shape
    return _cseg(image_id, model_version, mask_path_rel, w, h, grupos, 'ok' if grupos else 'no_food', None)


def cseg_falha(image_id: str, model_version: str, status: str, mensagem: str, w=None, h=None) -> dict:
    """C-SEG de invalid_image ou error: mask_path nulo, groups vazio, mensagem explicita."""
    assert status in ('invalid_image', 'error')
    return _cseg(image_id, model_version, None, w, h, [], status, mensagem)


def _cseg(image_id, model_version, mask_path, w, h, grupos, status, erro):
    return {'contract_version': CONTRATO, 'image_id': image_id, 'model_version': model_version,
            'label_map_version': LABEL_MAP_VERSION, 'mask_path': mask_path, 'width_px': w, 'height_px': h,
            'status': status, 'error_message': erro, 'groups': grupos}


def salvar_json(caminho, obj):
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    Path(caminho).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                             encoding='utf-8', newline='\n')


# ---------------------------------------------------------------- inferencia com o modelo (torch)
def carregar_modelo(caminho_pt, device='cpu', congelamento: dict | None = None):
    """Carrega so os pesos do best.pt da A3. Devolve (modelo, model_version).
    Com `congelamento` (de carregar_congelamento), recusa checkpoint com SHA-256 diferente do congelado."""
    import hashlib
    import torch
    from torchvision.models.segmentation import deeplabv3_mobilenet_v3_large
    sha = hashlib.sha256(Path(caminho_pt).read_bytes()).hexdigest()
    if congelamento is not None and sha != congelamento['checkpoint_sha256']:
        raise ValueError(f'checkpoint diferente do congelado na A4: sha {sha[:12]} != '
                         f"{congelamento['checkpoint_sha256'][:12]}")
    ck = torch.load(caminho_pt, map_location=device, weights_only=False)
    assert ck.get('label_map_version') == LABEL_MAP_VERSION, 'checkpoint de outro label map'
    m = deeplabv3_mobilenet_v3_large(weights=None, weights_backbone=None, num_classes=N_CLASSES, aux_loss=False)
    m.load_state_dict(ck['model'])
    m.eval().to(device)
    mv = f"deeplabv3_mnv3l_fs103_A3_ep{int(ck['epoca']):02d}_sha-{sha[:12]}"
    if congelamento is not None:
        assert mv == congelamento['model_version'], f"model_version {mv} != congelado {congelamento['model_version']}"
    return m, mv


def ampliar_em_faixas(logits, H: int, W: int, faixa: int = 256):
    """Equivale a F.interpolate(logits, (H, W), 'bilinear', align_corners=False), mas em faixas de linhas.
    Devolve (rotulos uint8 HxW, soma do softmax por classe, contagem por classe)."""
    import torch
    import torch.nn.functional as F
    _, C, h, w = logits.shape
    xs = (torch.arange(W, dtype=torch.float32) + 0.5) * (w / W) - 0.5
    gx = (2 * xs + 1) / w - 1                                  # coordenada normalizada (align_corners=False)
    rot = np.empty((H, W), np.uint8)
    soma = np.zeros(C, np.float64)
    cont = np.zeros(C, np.int64)
    for y0 in range(0, H, faixa):
        y1 = min(H, y0 + faixa)
        ys = (torch.arange(y0, y1, dtype=torch.float32) + 0.5) * (h / H) - 0.5
        gy = (2 * ys + 1) / h - 1
        grade = torch.stack(torch.meshgrid(gy, gx, indexing='ij')[::-1], dim=-1)[None]   # (1, faixa, W, 2) = (x, y)
        z = F.grid_sample(logits.float(), grade.to(logits.device), mode='bilinear', padding_mode='border',
                          align_corners=False)[0]
        p = torch.softmax(z, 0)
        pmax, arg = p.max(0)
        a = arg.cpu().numpy().astype(np.int64)
        rot[y0:y1] = a.astype(np.uint8)
        soma += np.bincount(a.ravel(), weights=pmax.cpu().numpy().ravel().astype(np.float64), minlength=C)
        cont += np.bincount(a.ravel(), minlength=C)
    return rot, soma, cont


def inferir(model, img_rgb: Image.Image, lado_menor: int = 512, device='cpu'):
    """Rotulos no tamanho original e score medio por classe presente."""
    import torch
    W, H = img_rgb.size
    esc = lado_menor / min(W, H)
    pequena = img_rgb.resize((max(1, round(W * esc)), max(1, round(H * esc))), Image.BILINEAR)
    x = ((np.asarray(pequena, np.float32) / 255.0 - MEDIA) / DESVIO).transpose(2, 0, 1)
    with torch.no_grad():
        logits = model(torch.from_numpy(x)[None].to(device))['out']
    rot, soma, cont = ampliar_em_faixas(logits, H, W)
    scores = {c: float(soma[c] / cont[c]) for c in np.nonzero(cont)[0] if c != 0}
    return rot, scores


def exportar(c_image: dict, raiz, model, model_version: str, label_map: dict, device='cpu',
             limiares: dict | None = None, pasta_mascaras: str = 'cseg') -> dict:
    """C-IMAGE -> C-SEG com o modelo. Erros viram status explicito, nunca no_food.
    `limiares`: congelamento da A4 (liga score_baixo e classe_fraca). `pasta_mascaras`: relativa a `raiz`;
    o padrao 'cseg' so muda por acordo com o B no J3 (condicao C2)."""
    iid = c_image['image_id']
    try:
        img = ler_imagem(Path(raiz) / c_image['image_path'])
    except ImagemInvalida as e:
        return cseg_falha(iid, model_version, 'invalid_image', str(e))
    try:
        rot, scores = inferir(model, img, device=device)
        return cseg_de_mascara(rot, iid, model_version, label_map, raiz, f'{pasta_mascaras}/{iid}_mask.png',
                               scores, limiares)
    except Exception as e:  # noqa: BLE001 - falha do modelo vira status error explicito
        return cseg_falha(iid, model_version, 'error', f'{type(e).__name__}: {e}', *img.size)

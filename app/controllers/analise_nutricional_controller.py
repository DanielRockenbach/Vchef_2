from contextlib import suppress
import csv
from datetime import datetime
from functools import lru_cache, wraps
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Lock
from time import time
from uuid import uuid4

from flask import Blueprint, current_app, request
from flask_login import current_user, login_required
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.controllers.auth_controller import erro
from app.models.conexao import db


bp = Blueprint('analise_nutricional', __name__, url_prefix='/api/analises-nutricionais')
lock = Lock()
MODOS = {'rapida': ('rapid', 'rapid.json'), 'detalhada': ('segment', 'detailed.json')}
PRAZO = 3600
UPLOAD = 8 * 1024 * 1024


class Escolha(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    group_id: str = Field(min_length=1, max_length=80)
    source_record_id: str = Field(min_length=1, max_length=12)
    mass_g: float = Field(gt=0, le=1_000_000, allow_inf_nan=False)
    motivo_correcao: str = Field(default='', max_length=500)


class Revisao(BaseModel):
    model_config = ConfigDict(extra='forbid')
    escolhas: list[Escolha] = Field(max_length=104)
    excluidos: list[str] = Field(max_length=104)


class FalhaAnalise(Exception):
    def __init__(self, code, message, status):
        self.code, self.message, self.status = code, message, status


def operacao(view):
    @wraps(view)
    @login_required
    def guarded(*args, **kwargs):
        if not lock.acquire(blocking=False):
            return erro('analysis_busy', 'Outra análise está em processamento. Tente novamente.', 409)
        try:
            return view(*args, **kwargs)
        except FalhaAnalise as error:
            return erro(error.code, error.message, error.status)
        finally:
            lock.release()
    return guarded


@bp.after_request
def sem_cache(resposta):
    resposta.headers['Cache-Control'] = 'no-store'
    return resposta


def pasta(id):
    return Path(current_app.config['J3_RUNTIME']) / str(id)


def retirar_arquivos(id):
    with suppress(FileNotFoundError):
        shutil.rmtree(pasta(id))


def carregar(id):
    row = db.get_conexao().execute(
        'SELECT image_id, expira_em, resultado_salvo FROM analise_nutricional WHERE id = ? AND id_usuario = ?',
        (str(id), current_user.get_id()),
    ).fetchone()
    if row is None or (row[2] is None and row[1] <= time()):
        raise FalhaAnalise('not_found', 'Análise indisponível.', 404)
    return row


def limpar_expiradas(conexao):
    expiradas = conexao.execute(
        'SELECT id FROM analise_nutricional WHERE resultado_salvo IS NULL AND expira_em <= ?', (int(time()),),
    ).fetchall()
    for (id,) in expiradas:
        retirar_arquivos(id)
    with conexao:
        conexao.executemany('DELETE FROM analise_nutricional WHERE id = ?', expiradas)


def ler(folder, name):
    file = folder/name
    return json.loads(file.read_bytes()) if file.is_file() else None


def executar(id, image_id, modo):
    config = current_app.config
    if not all(config.get(k) for k in ('J3_PYTHON', 'J3_A3', 'J3_F4')):
        raise FalhaAnalise('analysis_unavailable', 'A análise nutricional precisa ser configurada no servidor.', 503)
    env = {**os.environ, 'PYTHONDONTWRITEBYTECODE':'1', 'PYTHONIOENCODING':'utf-8',
           'OMP_NUM_THREADS':'2', 'MKL_NUM_THREADS':'2', 'OPENBLAS_NUM_THREADS':'2'}
    cmd = [config['J3_PYTHON'], '-B', Path(__file__).resolve().parents[1]/'nutricao/worker.py',
           modo, config['J3_ENGINE'], pasta(id), image_id, config['J3_A3'], config['J3_F4']]
    try:
        proc = subprocess.run([str(x) for x in cmd], timeout=90, capture_output=True,
                              encoding='utf-8', env=env)
    except (OSError, subprocess.TimeoutExpired):
        raise FalhaAnalise('analysis_unavailable', 'O motor está indisponível. Tente novamente.', 503)
    if proc.returncode == 21:
        raise FalhaAnalise('invalid_image', 'Use uma foto JPEG ou PNG legível de até 16 megapixels.', 422)
    if proc.returncode == 22:
        raise FalhaAnalise('invalid_review', 'A revisão tem itens incompatíveis com a segmentação ou o catálogo.', 422)
    if proc.returncode:
        current_app.logger.warning('Motor J3 falhou na operação %s (%s)', modo, proc.returncode)
        raise FalhaAnalise('analysis_unavailable', 'O motor está indisponível. Tente novamente.', 503)


@lru_cache(maxsize=2)
def catalogo(engine):
    path = Path(engine)/'dependencies/B4'
    with (path/'B3_catalogo_TACO_revisado.csv').open(encoding='utf-8-sig',newline='') as f:
        foods = {r['source_record_id']: {'id':r['source_record_id'], 'nome':r['canonical_name'],
                    'preparo':r['preparation_name']} for r in csv.DictReader(f)}
    with (path/'class_to_food_map.csv').open(encoding='utf-8-sig',newline='') as f:
        options = {}
        for r in csv.DictReader(f):
            if r['mapping_status']=='verified' and r['source_record_id'] in foods:
                options.setdefault(int(r['class_id']), []).append(r['source_record_id'])
    return foods, options


def estado(id, row):
    image_id, _, saved = row
    if saved:
        return {**json.loads(saved), 'salva':True}
    folder = pasta(id)
    fast, detailed, meal = (ler(folder, n) for n in ('rapid.json','detailed.json','meal.json'))
    rapid = None if not fast else {'status':fast['status'], 'kcal':(fast.get('c_global') or {}).get('predicted_total_kcal')}
    detail = None
    if detailed:
        seg = detailed.get('c_seg') or {}
        _, options = catalogo(str(current_app.config['J3_ENGINE']))
        detail = {'status':detailed['status'],'grupos':[
            {'id':g['group_id'],'classe':g['class_name'],'motivos':g['review_reasons'],'opcoes':options.get(g['class_id'],[])}
            for g in seg.get('groups',[])
        ]}
    return {'id':str(id), 'image_id':image_id, 'rapida':rapid, 'detalhada':detail, 'refeicao':meal, 'salva':False}


@bp.get('/catalogo')
@login_required
def get_catalogo():
    return {'alimentos':list(catalogo(str(current_app.config['J3_ENGINE']))[0].values())}


@bp.post('')
@operacao
def criar():
    request.max_content_length = UPLOAD
    mode = request.form.get('modo')
    photo = request.files.get('foto')
    if mode not in MODOS or not photo:
        return erro('invalid_upload', 'Selecione uma foto e um modo de análise.', 422)
    id = uuid4()
    image_id = f"ext_{datetime.now():%Y%m%d}_001"
    folder = pasta(id)
    folder.mkdir(parents=True, exist_ok=False)
    conexao = db.get_conexao()
    try:
        limpar_expiradas(conexao)
        photo.save(folder/'entrada')
        executar(id,image_id,MODOS[mode][0])
        with conexao:
            conexao.execute('INSERT INTO analise_nutricional VALUES (?,?,?,?,NULL)',
                            (str(id),current_user.get_id(),image_id,int(time())+PRAZO))
    except Exception:
        retirar_arquivos(id)
        raise
    return estado(id,carregar(id)), 201


@bp.get('/<uuid:id>')
@operacao
def consultar(id):
    return estado(id,carregar(id))


@bp.post('/<uuid:id>/modos')
@operacao
def modo(id):
    row=carregar(id)
    if row[2]:
        return erro('analysis_finished','Esta análise já está salva.',409)
    data=request.get_json(silent=True)
    key=data.get('modo') if isinstance(data,dict) else None
    if not isinstance(key, str) or key not in MODOS:
        return erro('invalid_mode','Escolha um modo de análise.',422)
    action,result=MODOS[key]
    folder=pasta(id)
    if not (folder/result).is_file():
        if action == 'segment':
            # A failed process may have produced a mask before writing its result.
            (folder/'cseg'/f'{row[0]}_mask.png').unlink(missing_ok=True)
        executar(id,row[0],action)
    return estado(id,row)


@bp.put('/<uuid:id>/revisao')
@operacao
def revisar(id):
    row=carregar(id)
    folder=pasta(id)
    detail=None if row[2] else ler(folder,'detailed.json')
    seg=(detail or {}).get('c_seg') or {}
    if seg.get('status')!='ok':
        return erro('analysis_not_ready','Execute a segmentação antes de revisar.',409)
    try:
        review=Revisao.model_validate(request.get_json(silent=True))
    except ValidationError:
        return erro('invalid_review','Confira os itens e as massas informadas.',422)
    foods,options=catalogo(str(current_app.config['J3_ENGINE']))
    groups={g['group_id']:g for g in seg['groups']}
    chosen=[x.group_id for x in review.escolhas]+review.excluidos
    if len(chosen)!=len(set(chosen)) or not set(chosen)<=groups.keys():
        return erro('invalid_review','Use cada grupo da análise uma única vez.',422)
    confirmed=[]
    for item in review.escolhas:
        food=foods.get(item.source_record_id)
        if food is None:
            return erro('invalid_review','Selecione um alimento do catálogo TACO.',422)
        class_id=groups[item.group_id]['class_id']
        correction=item.source_record_id not in options.get(class_id,[])
        if correction and not item.motivo_correcao:
            return erro('invalid_review','Informe o motivo da associação manual.',422)
        record={'image_id':row[0], 'group_id':item.group_id,'source_record_id':item.source_record_id,
                'alimento_confirmado':food['nome'],'mass_g':item.mass_g,
                'justificativa_revisao':item.motivo_correcao or 'Confirmação humana do alimento, preparo e massa.',
                'synthetic_fixture':False}
        if correction:
            record.update(correcao_categoria_manual=True,categoria_corrigida=food['nome'],
                          motivo_correcao_categoria=item.motivo_correcao)
        confirmed.append(record)
    (folder/'choices.json').write_text(json.dumps({'confirmed':confirmed,'excluded':review.excluidos}),encoding='utf-8')
    executar(id,row[0],'review')
    return estado(id,row)


@bp.post('/<uuid:id>/salvar')
@operacao
def salvar(id):
    row=carregar(id)
    if row[2]:
        retirar_arquivos(id)
        return estado(id,row)
    result=estado(id,row)
    if not result['refeicao'] and (result['rapida'] or {}).get('status')!='ok':
        return erro('analysis_not_ready','Conclua um modo de análise antes de salvar.',409)
    result['detalhada']=None
    conexao=db.get_conexao()
    with conexao:
        conexao.execute('UPDATE analise_nutricional SET resultado_salvo=? WHERE id=?',(json.dumps(result),str(id)))
    retirar_arquivos(id)
    return estado(id,carregar(id))


@bp.get('')
@operacao
def listar():
    rows=db.get_conexao().execute(
        'SELECT resultado_salvo FROM analise_nutricional WHERE id_usuario=? AND resultado_salvo IS NOT NULL ORDER BY rowid DESC',
        (current_user.get_id(),),
    ).fetchall()
    return {'analises':[{**json.loads(row[0]),'salva':True} for row in rows]}


@bp.delete('/<uuid:id>')
@operacao
def descartar(id):
    carregar(id)
    retirar_arquivos(id)
    conexao=db.get_conexao()
    with conexao:
        conexao.execute('DELETE FROM analise_nutricional WHERE id=?',(str(id),))
    return '',204

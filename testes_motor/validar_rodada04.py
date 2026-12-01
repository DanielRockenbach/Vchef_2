"""Regressão HTTP com os cinco casos privados. Requer os modelos reais."""
from hashlib import sha256
from io import BytesIO
import json
from math import isclose
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.models.conexao import db
from werkzeug.security import generate_password_hash

project, python, output = map(Path, sys.argv[1:])
t0=perf_counter()
rows=[]
with TemporaryDirectory(prefix='vchef_j3_', dir=output.parent) as tmp, ZipFile(project/'J3/Codigos/J3_5_Pratos_Atualizado_Rodada04_20261128.zip') as z:
    root=Path(tmp)
    runtime=root/'runtime'
    app=create_app({'TESTING':True,'DATABASE':root/'teste.db','DEMO_MODE':True,'SECRET_KEY':'test-only',
                    'DEMO_PASSWORD':'senha teste g2','J3_RUNTIME':runtime,'J3_PYTHON':python,
                    'J3_A3':project/'J3/mensagens/best.pt.zip','J3_F4':project/'J3/B6_2/nutrition5k_phase4_artifacts.zip'})
    base='/api/analises-nutricionais'
    user=app.test_client()
    other=app.test_client()
    passphrase='senha teste g2'
    with app.app_context():
        con=db.get_conexao()
        with con: con.execute('INSERT INTO usuario (nome,email,senha_hash) VALUES (?,?,?)',
                              ('Outro','outro@vchef.test',generate_password_hash(passphrase)))
    def login(client,email):
        token=client.get('/api/auth/csrf').json['csrf_token']
        resp=client.post('/api/auth/login',json={'email':email,'senha':passphrase},headers={'X-CSRF-Token':token})
        assert resp.status_code==200,resp.json
        return {'X-CSRF-Token':resp.json['csrf_token']}
    def expect(resp, code):
        assert resp.status_code==code,(resp.status_code,resp.json)
        return resp.json
    expect(user.get(base),401)
    headers=login(user,app.config['DEMO_EMAIL'])
    other_headers=login(other,'outro@vchef.test')
    expect(user.post(base,data={'modo':'rapida','foto':(BytesIO(b'xyz'),'foto.png')}),403)
    expect(user.post(base,data={'modo':'rapida','foto':(BytesIO(b'xyz'),'foto.png')},headers=headers),422)
    expect(user.post(base,data={'modo':'rapida','foto':(BytesIO(b'0'*(8*1024*1024)),'foto.png')},headers=headers),413)
    catalog=expect(user.get(base+'/catalogo'),200)
    assert len(catalog['alimentos'])==597
    for index in range(1,6):
        start=perf_counter()
        old_id=f'ext_20261128_81{index}'
        history=f'results/J3/{old_id}'
        photo=z.read(f'imagens/prato{index}.jfif')
        r=expect(user.post(base,data={'modo':'rapida','foto':(BytesIO(photo),f'prato{index}.jfif')},headers=headers),201)
        route=base+'/'+r['id']
        andir=runtime/r['id']
        new_id=r['image_id']
        assert r['rapida']['status']=='ok' and r['detalhada'] is None
        assert not (andir/'cseg').exists()
        png=next((andir/'imagens_normalizadas').glob('*.png'))
        norm=(sha256(png.read_bytes()).digest(),png.stat().st_mtime_ns)
        expect(other.get(route),404)
        expect(other.delete(route,headers=other_headers),404)
        d=expect(user.post(route+'/modos',json={'modo':'detalhada'},headers=headers),200)
        assert d['image_id']==new_id and d['rapida']==r['rapida'] and d['detalhada']['grupos']
        assert all('mask_path' not in g for g in d['detalhada']['grupos'])
        mask=next((andir/'cseg').glob('*.png'))
        if index==3:
            protected_mask=mask.stat().st_mtime_ns
            expect(user.post(route+'/modos',json={'modo':'detalhada'},headers=headers),200)
            assert mask.stat().st_mtime_ns==protected_mask
        compare = """from io import BytesIO
from PIL import Image, ImageChops
import sys
with Image.open(sys.argv[1]) as one, Image.open(BytesIO(sys.stdin.buffer.read())) as two:
    assert one.size == two.size and ImageChops.difference(one.convert('L'), two.convert('L')).getbbox() is None
"""
        subprocess.run([str(python), '-B', '-c', compare, str(mask)], check=True,
                       input=z.read(f'cseg/{old_id}_mask.png'))
        stamp=mask.stat().st_mtime_ns
        def reid(value): return value.replace(old_id,new_id,1)
        choices=[{'group_id':reid(item['group_id']),'source_record_id':item['source_record_id'],
                  'mass_g':item['mass_g'],'motivo_correcao':item.get('motivo_correcao_categoria','')}
                 for item in json.loads(z.read(f'{history}/escolhas_v03.json'))]
        excluded=[reid(g) for g in json.loads(z.read(f'{history}/excluidos_v03.json'))]
        if index==2:
            double=choices[:1]
            expect(user.put(route+'/revisao',json={'escolhas':double,'excluidos':[double[0]['group_id']]},headers=headers),422)
            no_reason=[{**choices[0],'motivo_correcao':''}]
            expect(user.put(route+'/revisao',json={'escolhas':no_reason,'excluidos':[]},headers=headers),422)
        rev=expect(user.put(route+'/revisao',json={'escolhas':choices,'excluidos':excluded},headers=headers),200)
        reference=json.loads(z.read(f'{history}/revisao_humana_v03.json'))['c_meal']
        meal=rev['refeicao']
        assert reference['status']==meal['status']
        old=reference['total_from_items']
        current=meal['total_from_items']
        if old is None:
            assert current is None
        else:
            assert current.keys()==old.keys() and all(isclose(value,old[k],rel_tol=0,abs_tol=1e-8) for k,value in current.items())
        cnn=rev['rapida']['kcal']
        delta=abs(cnn-reference['global_prediction']['predicted_total_kcal'])
        assert delta<=.01 and cnn==meal['global_prediction']['predicted_total_kcal']
        assert stamp==mask.stat().st_mtime_ns and norm==(sha256(png.read_bytes()).digest(),png.stat().st_mtime_ns)
        if index==3:
            saved=expect(user.post(route+'/salvar',headers=headers),200)
            assert saved['salva'] and not andir.exists() and expect(user.get(route),200)['refeicao']==meal
            assert len(expect(user.get(base),200)['analises'])==1
            assert not expect(other.get(base),200)['analises']
        else:
            expect(user.delete(route,headers=headers),204)
            assert not andir.exists()
        row={'caso':old_id,'rapida_kcal':cnn,'delta_F4_kcal':delta,'C_MEAL':meal['status'],
             'TACO_kcal':None if current is None else current['kcal'],'pixels_divergentes':0,
             'mesmo_png':True,'revisao_sem_refazer_mascara':True,'segundos':round(perf_counter()-start,2)}
        rows.append(row)
        print(row,flush=True)
output.write_text(json.dumps({'estado':'cinco_pratos_aprovados_pela_API','segundos':round(perf_counter()-t0,2),
    'verificacoes':['login','CSRF','upload inválido e acima do limite','isolamento entre contas',
    'idempotência da segmentação','validação da revisão','salvamento sem fotos','descarte'],
    'casos':rows},indent=2,ensure_ascii=False)+'\n',encoding='utf-8')

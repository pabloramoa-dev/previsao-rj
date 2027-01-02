"""Reel das 6h com manchete regional, quadro com a cidade falada acesa e volume."""
import copy
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / 'hyperframes')]
import compor  # noqa: E402
from direto_ao_quadro import direto  # noqa: E402
from src.previsao_rj.editorial import boletim_util as bu  # noqa: E402


@pytest.fixture
def snap():
    guardados = sorted((RAIZ / 'data' / 'snapshots').glob('20*.json'))
    fonte = guardados[-1] if guardados else RAIZ / 'tests' / 'fixtures' / 'snapshot_rj.json'
    s = json.loads(fonte.read_text(encoding='utf-8'))
    for bloco in ('today', 'tomorrow'):
        for l in [*s['forecast'][bloco]['locations'], *(s['forecast'][bloco].get('giro') or [])]:
            l['rain_mm'], l['wind_gust_max_kmh'] = 1, 30
    return s


def test_pauta_da_manha_usa_o_boletim_util_e_abre_com_o_estado(snap):
    assert bu.aplica('chove_onde')
    b = bu.gerar(snap, 'chove_onde')
    assert b[0]['fala'].startswith('Hoje ') and b[0]['tipo'] == 'nenhum'
    assert b[1]['tipo'] == 'resumo'
    assert not any('Probabilidade não indica' in x['fala'] for x in b)
    assert sum('ensação de até' in x['fala'] for x in direto(b)) <= 1


def test_risco_continua_abrindo_com_o_lugar(snap):
    vento = copy.deepcopy(snap)
    vento['forecast']['today']['locations'][0]['wind_gust_max_kmh'] = 80
    assert not bu.gerar(vento, 'chove_onde')[0]['fala'].startswith('Hoje ')
    chuva = copy.deepcopy(snap)
    chuva['forecast']['today']['locations'][0]['rain_mm'] = 70
    assert 'preste atenção' in bu.gerar(chuva, 'chove_onde')[0]['fala']


@pytest.mark.parametrize('rajada,tipo,fala', [(48, 'gancho', 'Vento: '), (75, 'alerta', 'Vento forte: ')])
def test_tela_vermelha_so_para_vento_perigoso(snap, rajada, tipo, fala):
    snap['forecast']['tomorrow']['locations'][0]['wind_gust_max_kmh'] = rajada
    b = direto(bu.gerar(snap, 'amanha_no_rio'))
    vento = next(x for x in b if x['fala'].startswith(fala))
    assert vento['tipo'] == tipo
    assert b.index(vento) > next(i for i, x in enumerate(b) if x['tipo'] == 'resumo')


def test_cidade_casa_pelo_nome_completo():
    cidades = [{'nome': n} for n in ('Rio das Ostras', 'Rio Bonito', 'Niterói')]
    palavras = [{'w': w, 's': i, 'b': 1} for i, w in enumerate('Máximas: Rio Bonito, 33; Niterói, 30.'.split())]
    assert compor.horarios_das_cidades(cidades, palavras, {1}, 9) == [None, (1, 4), (4, 9)]


def test_quadro_de_oito_termina_acima_do_apresentador():
    cidades = [dict(nome=f'Lugar {i}', min=20, max=30) for i in range(8)]
    html = compor.cena_quadro({'ceu': 'sol', 'dur': 9}, dict(id='q', tipo='quadro', ini=0, batidas=[0]),
                              [dict(dados=dict(cidades=cidades, titulo='HOJE'))])
    alto = int(re.search(r'--h:(\d+)px', html)[1])
    assert 312 + 12 + 8 * alto <= 1025


@pytest.fixture
def som():
    pytest.importorskip('numpy')        # o CI leve não instala o motor de vídeo
    import gerar_hf
    return gerar_hf


def test_falha_ao_medir_o_som_nao_derruba_o_reel(som):
    assert som.filtro_volume('nao_existe.wav') == ''


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='sem ffmpeg')
def test_volume_chega_ao_alvo(tmp_path, som):
    wav = tmp_path / 'a.wav'
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=f=400:d=6,volume=2dB', str(wav)], check=True)
    assert abs(som.medir_som(wav, som.filtro_volume(wav)) - som.ALVO_LUFS) < 0.5

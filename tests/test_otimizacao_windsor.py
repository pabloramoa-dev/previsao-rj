"""Regressões da revisão editorial baseada nos resultados do canal."""
from copy import deepcopy
import pytest
from src.previsao_rj.editorial.formats import gancho_manha
from src.previsao_rj.publish.policy import limpar_legenda
from src.previsao_rj.publish.instagram import caption_hash
from scripts.build_caption import finalizar_legenda


def test_risco_fora_da_metropole_tem_prioridade(snapshot):
    snap = deepcopy(snapshot)
    for l in snap['forecast']['today']['locations']:
        l.update(max_c=32, rain_mm=0, wind_gust_max_kmh=15)
    snap['forecast']['today']['giro'] = [dict(id='interior', name='Interior',
        min_c=22, max_c=30, rain_mm=80, wind_gust_max_kmh=15)]
    b = gancho_manha(snap)
    assert 'Interior' in b['fala'] and '80 milímetros' in b['fala']
    assert b['dados']['local'] == 'Interior'


def test_gancho_nao_inventa_temperatura(snapshot):
    snap = deepcopy(snapshot)
    snap['forecast']['today']['giro'] = []
    for l in snap['forecast']['today']['locations']:
        l['max_c'] = float('nan')
    with pytest.raises(ValueError):
        gancho_manha(snap)


def test_legenda_fallback_usa_data_local():
    s = {'generated_at': '2026-12-30T01:00:00Z', 'forecast': {'today': {}}}
    assert finalizar_legenda('Tempo #Rio', s, None) == 'Previsão para hoje: 29/12/2026.\n\nTempo'


def test_hashtags_nao_permitam_republicar_mesma_legenda():
    assert caption_hash('Hoje: 32 graus. #Rio #Previsão') == caption_hash('HOJE: 32 graus.')
    assert limpar_legenda('Hoje. #RJ\n\n\nComente seu bairro!') == 'Hoje.\n\nComente seu bairro!'
    assert caption_hash('29/12: calor') != caption_hash('30/12: calor')


@pytest.mark.parametrize(('idade', 'janela'), [(25, '24h'), (48.3, '48h'), (51, None), (74, '72h')])
def test_coleta_janela_48h_sem_misturar_idades(tmp_path, monkeypatch, idade, janela):
    from datetime import datetime, timezone, timedelta
    from tools.channel_ops import collect
    monkeypatch.setenv('IG_ACCESS_TOKEN', 'test-token')
    monkeypatch.setenv('IG_USER_ID', 'test-user')
    agora = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)
    def request(base, endpoint, token, params):
        if endpoint == 'test-user':
            return {'username': 'previsaorj'}
        if endpoint.endswith('/media'):
            return {'data': [{'id': 'media', 'timestamp': (agora-timedelta(hours=idade)).isoformat(), 'media_type': 'VIDEO'}]}
        return {'data': [{'name': 'views', 'values': [{'value': 100}]}]}
    r = collect(tmp_path, 'previsaorj', request=request, now=agora)
    assert [m['window'] for m in r['measurements']] == ([janela] if janela else [])
    r2 = collect(tmp_path, 'previsaorj', request=request, now=agora)
    assert r2['measurements'] == r['measurements']

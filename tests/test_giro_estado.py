"""Giro pelo estado: todas as regiões em todo vídeo, de manhã e à noite."""
from copy import deepcopy
from datetime import date, timedelta

from src.previsao_rj.collectors.base import SourceResult
from src.previsao_rj.editorial import boletim_util, formats
from src.previsao_rj.editorial.giro import do_snapshot, grupos, lugares_do_dia
from src.previsao_rj.normalizers import snapshot as snap
from src.previsao_rj.publish.caption import build_caption

DIAS = [(date(2026, 12, 27) + timedelta(days=n)).isoformat() for n in range(120)]


def com_giro(snapshot):
    """O snapshot da fixture com previsão de teste para os lugares do dia."""
    s = deepcopy(snapshot)
    hoje = s['forecast']['today']
    hoje['giro'] = [dict(id=l['id'], name=l['name'], min_c=20 + n, max_c=30 + n,
                         rain_probability_pct=10, rain_mm=0, wind_gust_max_kmh=20)
                    for n, l in enumerate(lugares_do_dia(hoje['date']))]
    return s


SUL_FLUMINENSE = {'volta_redonda', 'barra_mansa', 'resende', 'barra_do_pirai', 'itatiaia',
                  'porto_real', 'pirai', 'pinheiral', 'rio_claro', 'quatis', 'valenca',
                  'rio_das_flores', 'angra_dos_reis'}


def test_lista_tem_79_municipios_sem_o_sul_fluminense():
    locais = [l for g in grupos() for l in g['locais']]
    municipios = {l['municipality'] for l in locais}
    assert len(municipios) == 79 and not municipios & SUL_FLUMINENSE
    assert len({l['id'] for l in locais}) == len(locais)
    assert all(-23.4 < l['latitude'] < -20.7 and -44.9 < l['longitude'] < -40.9 for l in locais)


def test_todo_dia_passa_por_todas_as_regioes():
    for d in DIAS:
        for noite in (False, True):
            assert {l['zone'] for l in lugares_do_dia(d, noite)} == {g['id'] for g in grupos()}


def test_noite_nao_repete_a_manha_do_mesmo_dia_nem_a_do_dia_seguinte():
    ids = lambda d, noite: {l['id'] for l in lugares_do_dia(d, noite)}
    for hoje, amanha in zip(DIAS, DIAS[1:]):
        assert not ids(hoje, True) & (ids(hoje, False) | ids(amanha, False))


def test_reel_da_noite_mostra_o_giro_de_amanha(snapshot):
    s = deepcopy(snapshot)
    f = s['forecast']
    f['tomorrow']['giro'] = [dict(id=l['id'], name=l['name'], min_c=20 + n, max_c=30 + n)
                             for n, l in enumerate(lugares_do_dia(f['today']['date'], noite=True))]
    batidas = boletim_util.gerar(s, 'amanha_no_rio')
    quadros = [b for b in batidas if b['tipo'] == 'resumo']
    assert [q['dados']['titulo'] for q in quadros] == ['AMANHÃ NA REGIÃO', 'GIRO PELO ESTADO']
    nomes = [l['name'] for l in f['tomorrow']['giro']]
    lidos = {c['id'] for c in quadros[0]['dados']['cidades']}
    assert all((l['name'] in quadros[1]['fala']) != (l['id'] in lidos) for l in f['tomorrow']['giro'])
    legenda = boletim_util.legenda_util(s, batidas, True)
    assert all(n in legenda for n in nomes) and len(legenda) < 1900
    del f['tomorrow']['giro']
    assert len([b for b in boletim_util.gerar(s, 'amanha_no_rio') if b['tipo'] == 'resumo']) == 1


def test_estado_inteiro_aparece_no_ciclo_do_maior_grupo():
    ciclo = max(len(g['locais']) for g in grupos())
    vistos = {l['id'] for d in DIAS[:ciclo] for l in lugares_do_dia(d)}
    assert vistos == {l['id'] for g in grupos() for l in g['locais']}


def test_abertura_nao_volta_em_uma_semana():
    abre = [lugares_do_dia(d)[0]['id'] for d in DIAS]
    assert all(len(set(abre[i:i + 8])) == 8 for i in range(len(abre) - 8))


def test_reel_abre_com_o_lugar_do_dia_e_mostra_as_seis_regioes(snapshot):
    s = com_giro(snapshot)
    pauta = next(c for c in formats.evaluate(s) if c['format'] == 'chove_onde')
    beats = formats.prepare(s, 'chove_onde', topic=pauta['topic'])['beats']
    giro = do_snapshot(s)
    assert giro[0]['name'] in beats[0]['fala']
    cartoes = [b for b in beats if b['tipo'] == 'resumo']
    assert cartoes[0]['dados']['titulo'] == 'GIRO PELO ESTADO'
    assert len(cartoes[0]['dados']['cidades']) == 6 and len(cartoes) == 2
    legenda = build_caption(s, pauta)
    assert all(l['name'] in legenda for l in giro)


def test_vento_de_risco_abre_antes_do_giro(snapshot, monkeypatch):
    s = com_giro(snapshot)
    alvo = s['forecast']['today']['giro'][2]
    alvo['wind_gust_max_kmh'] = 90
    pauta = dict(next(c for c in formats.evaluate(s) if c['format'] == 'chove_onde'), topic='vento')
    monkeypatch.setattr(formats, 'evaluate', lambda *a, **k: [pauta])
    beats = formats.prepare(s, 'chove_onde')['beats']
    assert beats[0]['fala'].startswith('Atenção') and alvo['name'] in beats[0]['fala']
    assert beats[2]['dados'].get('titulo') == 'GIRO PELO ESTADO'


def test_sem_coleta_do_giro_vale_a_abertura_antiga(snapshot):
    s = deepcopy(snapshot)
    s['forecast']['today']['locations'] = s['forecast']['today']['locations'][:3]
    assert do_snapshot(s) == []


def test_giro_nao_entra_nos_pontos_fixos(collected, tier1_locations):
    doc = snap.build(collected, tier1_locations)
    fixos = len(doc['forecast']['today']['locations'])
    lugar = dict(lugares_do_dia(DIAS[0])[1])
    crus = {m: SourceResult(name=m, status='ok', payload={'points': {
        lugar['id']: next(iter(r.payload['points'].values()))}}) for m, r in collected.items()}
    snap.anexar_giro(doc, crus, [lugar])
    assert [e['id'] for e in doc['forecast']['today']['giro']] == [lugar['id']]
    assert len(doc['forecast']['today']['locations']) == fixos
    snap.anexar_giro(doc, crus, [lugar], 'tomorrow')
    assert [e['id'] for e in doc['forecast']['tomorrow']['giro']] == [lugar['id']]

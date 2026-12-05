"""Regressão do rodízio dos Lagos e da sexta fixa."""
from copy import deepcopy
from datetime import date, timedelta
from src.previsao_rj import config
from src.previsao_rj.editorial.cinco import cidade_lagos, LAGOS_IDS
from src.previsao_rj.editorial.formats import rio_antes_de_sair, amanha_no_rio

def test_cadastro_e_rotacao():
    locais = config.locations_by_tier(1)
    assert {l['id'] for l in locais if l['zone'] == 'regiao_dos_lagos'} == LAGOS_IDS
    dias = [date(2026, 12, 4) + timedelta(days=i) for i in range(28)]
    assert all(cidade_lagos(d) == 'cabo_frio' for d in dias if d.weekday() == 4)
    assert all(cidade_lagos(d) != 'cabo_frio' for d in dias if d.weekday() != 4)
    assert {cidade_lagos(d) for d in dias} == LAGOS_IDS

def test_sexta_nos_dois_turnos(snapshot):
    doc = deepcopy(snapshot)
    doc['forecast']['today']['date'] = '2026-12-04'
    doc['forecast']['tomorrow']['date'] = '2026-12-05'
    for turno, maxima in [('today', 30), ('tomorrow', 28)]:
        doc['forecast'][turno]['locations'].append({
            'id': 'cabo_frio', 'name': 'Cabo Frio', 'zone': 'regiao_dos_lagos',
            'municipality': 'cabo_frio', 'min_c': 22, 'max_c': maxima,
            'rain_probability_pct': 20, 'wind_gust_max_kmh': 20})
    for montar, maxima in [(rio_antes_de_sair, 30), (amanha_no_rio, 28)]:
        res = next(b for b in montar(doc, False) if b['tipo'] == 'resumo')
        assert res['dados']['cidades'][-1]['id'] == 'cabo_frio'
        assert res['dados']['cidades'][-1]['max'] == maxima
        assert 'Cabo Frio' in res['fala']
        assert len(res['dados']['cidades']) == 7

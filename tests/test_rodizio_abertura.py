"""A cidade que abre o Reel da manhã não pode se repetir todo dia."""
from datetime import date, timedelta

from src.previsao_rj import config
from src.previsao_rj.editorial.rodizio import ORDEM, ordenar_abertura

LOCAIS = [dict(id=i, name=i, max_c=35, rain_probability_pct=10,
               wind_gust_max_kmh=30, rain_mm=2) for i in sorted(ORDEM)]
PAR = ['armacao_dos_buzios', 'nova_iguacu']


def test_ordem_cobre_todos_os_pontos_coletados():
    assert set(ORDEM) == {l['id'] for l in config.locations_by_tier(1)}
    assert len(ORDEM) == len(set(ORDEM))


def test_abertura_nao_repete_no_ciclo_e_mantem_o_contraste():
    dias = [date(2026, 12, 20) + timedelta(days=n) for n in range(len(ORDEM))]
    saidas = [ordenar_abertura(LOCAIS, PAR, 'temperatura', d.isoformat()) for d in dias]
    assert len({s[0]['id'] for s in saidas}) == len(ORDEM)
    assert all(set(PAR) <= {l['id'] for l in s} and len(s) <= 3 for s in saidas)


def test_risco_de_vento_fura_a_fila():
    locais = [dict(l) for l in LOCAIS]
    next(l for l in locais if l['id'] == 'marica')['wind_gust_max_kmh'] = 75
    for n in range(5):
        d = (date(2026, 12, 20) + timedelta(days=n)).isoformat()
        assert ordenar_abertura(locais, ['marica', 'meier'], 'vento', d)[0]['id'] == 'marica'


def test_janela_de_chuva_so_abre_com_cidade_da_pauta():
    for n in range(len(ORDEM)):
        d = (date(2026, 12, 20) + timedelta(days=n)).isoformat()
        assert {l['id'] for l in ordenar_abertura(LOCAIS, PAR, 'janela_chuva', d)} == set(PAR)


def test_sem_o_dado_passa_para_a_proxima():
    d = '2026-12-27'
    primeira = ordenar_abertura(LOCAIS, PAR, 'temperatura', d)[0]['id']
    sem = [dict(l, max_c=None) if l['id'] == primeira else l for l in LOCAIS]
    segunda = ordenar_abertura(sem, PAR, 'temperatura', d)[0]['id']
    assert segunda == ORDEM[(ORDEM.index(primeira) + 1) % len(ORDEM)]

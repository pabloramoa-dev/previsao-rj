from src.previsao_rj.editorial.cinco import cinco_regioes, cidade_lagos, REGIOES, LAGOS_IDS

def test_abertura_alterna_por_turno(monkeypatch):
    locais = [
        dict(id=i, name=i, zone=zonas[0] if zonas else '', min_c=20, max_c=30)
        for _, ids, zonas in REGIOES for i in ids
    ]
    locais += [dict(id=i, name=i, zone='regiao_dos_lagos', min_c=21, max_c=29)
               for i in LAGOS_IDS]
    monkeypatch.setenv('PREVISAO_RJ_HORA_ALVO', '6')
    manha = cinco_regioes(locais, data_publicacao='2026-12-23')
    monkeypatch.setenv('PREVISAO_RJ_HORA_ALVO', '18')
    noite = cinco_regioes(list(reversed(locais)), data_publicacao='2026-12-23')
    assert len(manha) == len(noite) == 7
    assert manha[0]['regiao'] != noite[0]['regiao']
    assert manha[-1]['regiao'] == noite[-1]['regiao'] == 'Região dos Lagos'
    assert manha[-1]['id'] != noite[-1]['id']
    assert cidade_lagos('2026-12-25') == 'cabo_frio'
    monkeypatch.setenv('PREVISAO_RJ_HORA_ALVO', '6')
    assert cidade_lagos('2026-12-25') == 'cabo_frio'


def test_extremo_tem_prioridade(monkeypatch):
    monkeypatch.setenv('PREVISAO_RJ_HORA_ALVO', '6')
    locais = [dict(id=ids[0], name=ids[0], min_c=20, max_c=30)
              for _, ids, _ in REGIOES]
    locais.append(dict(id='nova_iguacu', name='Nova Iguaçu', zone='baixada',
                       min_c=20, max_c=30, rain_mm=65))
    locais.append(dict(id='araruama', name='Araruama', min_c=20, max_c=30, rain_mm=35))
    linhas = cinco_regioes(locais, data_publicacao='2026-12-23')
    assert linhas[0]['id'] == 'nova_iguacu'
    assert linhas[1]['id'] == 'araruama'
    assert len(linhas) == 7

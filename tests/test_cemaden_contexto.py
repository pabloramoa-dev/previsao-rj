import datetime as dt
import pytest
from zoneinfo import ZoneInfo
from plantao_rj.cemaden_contexto import selecionar, complementar_legenda

def test_regional_nao_e_aviso_municipal():
    agora=dt.datetime(2026,12,21,14,tzinfo=ZoneInfo("America/Sao_Paulo"))
    doc={"data":"2026-12-21","status":"verificado","publicacao":False,
         "conferido_em":"2026-12-21T12:40:00-03:00",
         "fonte":"https://www.gov.br/cemaden/pt-br/assuntos/riscos-geo-hidrologicos/21-12-2026-previsao-de-riscos-geo-hidrologicos/",
         "regioes":[{"uf":"RJ","regiao":"Petrópolis","tipo":"hidrológico","nivel":"moderado"},
                    {"uf":"SP","regiao":"Região B","tipo":"geológico","nivel":"alto"},
                    {"uf":"RJ","regiao":"Volta Redonda-Barra Mansa","tipo":"hidrológico","nivel":"alto"}]}
    contexto=selecionar(doc,agora)
    rel={"data":"2026-12-21","publicar":True,"eventos":[{"fonte":"INMET"}],"cemaden_regional":contexto}
    legenda=complementar_legenda("Aviso oficial",rel)
    assert "Cemaden" in legenda and "Petrópolis" in legenda and "Região B" not in legenda and "Volta Redonda" not in legenda
    assert "Não significa ocorrência em cada município" in legenda
    assert rel["eventos"]==[{"fonte":"INMET"}]
    assert complementar_legenda("Aviso oficial",{**rel,"publicar":False})=="Aviso oficial"
    assert complementar_legenda("Aviso oficial",{**rel,"eventos":[]})=="Aviso oficial"
    assert complementar_legenda("x"*2200,rel)=="x"*2200
    with pytest.raises(ValueError):
        selecionar({**doc,"data":"2026-12-20"},agora)
    with pytest.raises(ValueError):
        selecionar({**doc,"fonte":"https://example.org"},agora)

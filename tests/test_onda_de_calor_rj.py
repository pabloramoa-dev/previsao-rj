"""27/12/2026: o aviso vermelho de onda de calor (INMET 56876) foi ignorado pelo alerta do RJ."""
import datetime as dt
import json

import pytest

from plantao_rj import coletar, renderizar, roteiro_3d

MUN = ("Angra dos Reis - RJ (3300100), Rio de Janeiro - RJ (3304557), Niterói - RJ (3303302), "
       "Duque de Caxias - RJ (3301702), Cabo Frio - RJ (3300704), Volta Redonda - RJ (3306305), Campinas - SP (3509502)")
CAP = f"""<?xml version="1.0" encoding="UTF-8"?><alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
<identifier>urn:oid:2.49.0.0.76.0.2026.28999.1</identifier><sender>info.aviso@inmet.gov.br</sender>
<sent>2026-12-27T11:43:24-03:00</sent><status>Actual</status><msgType>Alert</msgType><scope>Public</scope>
<info><language>pt-BR</language><event>Onda de Calor</event><severity>Extreme</severity>
<onset>2026-12-27T08:45:00-03:00</onset><expires>2026-12-29T23:59:00-03:00</expires>
<description>INMET publica aviso iniciando em: 27/12/2026 08:45. Risco à saúde. Temperatura 5ºC acima da média por período maior do que 5 dias. </description>
<web>https://avisos.inmet.gov.br/56876</web>
<parameter><valueName>Municipios</valueName><value>{MUN}</value></parameter></info></alert>"""


class Resposta:
    content = CAP.encode()

    def json(self):
        return {"hoje": [{"id": 56876, "municipios": MUN}], "futuro": []}


@pytest.fixture
def aviso(monkeypatch):
    monkeypatch.setattr(coletar, "obter", lambda *a, **k: Resposta())
    agora = dt.datetime(2026, 12, 28, 13, 40, tzinfo=coletar.TZ)
    avisos = coletar.avisos_inmet(agora)
    assert len(avisos) == 1
    return agora, avisos


def test_onda_de_calor_vermelha_entra_no_dia_seguinte(aviso, tmp_path):
    from politica_alertas import filtrar_oficiais
    agora, avisos = aviso
    a = avisos[0]
    assert (a["tipo"], a["severidade"]) == ("calor", "Extreme")
    assert "Angra dos Reis" not in a["cidades"] and "Volta Redonda" not in a["cidades"]
    aceitos, _ = filtrar_oficiais(avisos, agora, raiz=str(tmp_path))
    assert aceitos == avisos


def test_roteiro_do_calor(aviso, tmp_path, monkeypatch):
    agora, avisos = aviso

    class Relogio(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return agora.astimezone(tz) if tz else agora.replace(tzinfo=None)

    for m in (renderizar, roteiro_3d):
        monkeypatch.setattr(m, "datetime", Relogio)
        monkeypatch.setattr(m, "OUT", tmp_path)
    (tmp_path / "consulta.json").write_text(json.dumps(
        {"emitido_em": agora.isoformat(), "publicar": True, "eventos": avisos}), encoding="utf-8")
    roteiro_3d.exportar()
    r = json.loads((tmp_path / "roteiro_3d.json").read_text(encoding="utf-8"))
    falas = " ".join(b["fala"] for b in r["beats"]).lower()
    assert "vermelho" in falas and "onda de calor" in falas
    assert "5 graus acima da média" in falas and "publica aviso" not in falas
    assert "sol forte" in falas and "alagad" not in (falas + r["legenda"].lower())
    assert "publica aviso" not in r["legenda"] and "Beba água" in r["legenda"]

"""Contexto regional informativo, separado dos avisos oficiais municipais."""
from __future__ import annotations
import datetime as dt
import re
import unicodedata
from urllib.parse import urlparse

import requests

BASE = "https://raw.githubusercontent.com/pabloramoa-dev/previsao-modelo/main/data/cemaden_regional/"
TIPOS = {"hidrológico", "geológico"}
NIVEIS = {"moderado", "alto", "muito alto"}
# RGI do IBGE, sem Volta Redonda-Barra Mansa, que pertence ao perfil SulFlu.
REGIOES_RJ = {"rio de janeiro","petropolis","campos dos goytacazes","macae rio das ostras cabo frio"}

def chave_regiao(nome):
    n = "".join(c for c in unicodedata.normalize("NFD", nome.lower()) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[-–—]", " ", n).split())

def selecionar(doc, agora):
    dia = agora.date().isoformat()
    url = urlparse(doc["fonte"])
    if (doc.get("data") != dia or doc.get("status") != "verificado" or doc.get("publicacao") is not False
        or url.scheme != "https" or url.netloc != "www.gov.br" or url.query or url.fragment
        or not re.fullmatch(r"/cemaden/pt-br/assuntos/riscos-geo-hidrologicos/" + agora.strftime("%d-%m-%Y") + r"-previsao-de-riscos-geo-hidrologicos(?:-\d+)?/?", url.path)):
        raise ValueError("Fonte regional não verificada para o dia atual")
    conferido = dt.datetime.fromisoformat(doc["conferido_em"])
    if conferido.tzinfo is None or conferido.astimezone(agora.tzinfo).date() != agora.date() or conferido > agora:
        raise ValueError("Conferência regional fora da data")
    regioes = []
    for item in doc["regioes"]:
        if item.get("uf") != "RJ":
            continue
        if item.get("tipo") not in TIPOS or item.get("nivel") not in NIVEIS:
            raise ValueError("Risco regional desconhecido")
        nome = item.get("regiao")
        if not isinstance(nome, str) or not nome.strip() or len(nome) > 150 or "\n" in nome or "#" in nome:
            raise ValueError("Região inválida")
        if chave_regiao(nome) not in REGIOES_RJ:
            continue
        if item not in regioes:
            regioes.append(item)
    return {"status":"verificado","data":dia,"fonte":doc["fonte"],"regioes":regioes}

def consultar(agora):
    try:
        resp = requests.get(BASE + agora.date().isoformat() + ".json", timeout=(5, 12), allow_redirects=False)
        if resp.status_code != 200 or len(resp.content) > 100000:
            raise ValueError("Fonte regional indisponível")
        return selecionar(resp.json(), agora)
    except (requests.RequestException, ValueError, TypeError, KeyError):
        return {"status":"indisponivel", "data":agora.date().isoformat(),"regioes":[]}

def complementar_legenda(legenda, rel):
    doc = rel.get("cemaden_regional") or {}
    if (not rel.get("publicar") or not rel.get("eventos")
        or doc.get("status") != "verificado" or doc.get("data") != rel.get("data")):
        return legenda
    grupos = {}
    for r in doc.get("regioes", []):
        grupos.setdefault((r["tipo"],r["nivel"]),[]).append(r["regiao"])
    if not grupos:
        return legenda
    partes = [f"risco {tipo} {nivel} nas regiões de "+", ".join(sorted(set(nomes))) for (tipo,nivel),nomes in sorted(grupos.items())]
    complemento = "\n\nCemaden/MCTI — previsão regional de hoje: "+"; ".join(partes)+". Não significa ocorrência em cada município."
    if len(legenda+complemento) <= 2200:
        return legenda+complemento
    return legenda  # nunca sacrificar a lista de avisos oficiais nem exceder a plataforma

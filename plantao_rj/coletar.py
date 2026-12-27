"""Plantão RJ independente: INMET CAP + dois modelos ICON/GFS.
Não importa componentes dos Reels nem do workflow antigo."""
import datetime as dt
import json
import math
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from politica_alertas import filtrar_oficiais as _pol_oficiais, filtrar_modelos as _pol_modelos

TZ = ZoneInfo("America/Sao_Paulo")
REGIOES = [
    ("Rio de Janeiro",-22.9068,-43.1729),("Niterói",-22.8832,-43.1034),
    ("Duque de Caxias",-22.7858,-43.3045),("Nova Iguaçu",-22.7592,-43.4511),
    ("São Gonçalo",-22.8268,-43.0634),("Belford Roxo",-22.764,-43.3992),
    ("São João de Meriti",-22.8058,-43.3729),("Nilópolis",-22.8075,-43.4139),
    ("Itaboraí",-22.7445,-42.8598),("Maricá",-22.9194,-42.8186)]
MODELOS=("icon_seamless","gfs_seamless")
INMET="https://apiprevmet3.inmet.gov.br/avisos/ativos"
IDAP="https://idapfile.mdr.gov.br/idap/api/rss/cap"
API="https://api.open-meteo.com/v1/forecast"
TIPOS={"TEMPESTADE":"temporal","CHUVAS INTENSAS":"chuva",
       "ACUMULADO DE CHUVA":"chuva","GRANIZO":"granizo",
       "VENDAVAL":"vento","CICLONE":"ciclone",
       "CICLONE EXTRATROPICAL":"ciclone",
       "CICLONE TROPICAL":"ciclone","CICLONE SUBTROPICAL":"ciclone",
       "ONDA DE CALOR":"calor"}
PRIORIDADE={"ciclone":6,"granizo":5,"temporal":4,"chuva":3,"vento":2}
NS={"c":"urn:oasis:names:tc:emergency:cap:1.2"}

def normal(s):
    return "".join(ch for ch in unicodedata.normalize("NFD",str(s)) if not unicodedata.combining(ch)).upper().strip()

# Recorte editorial: os 14 municípios da antiga mesorregião Sul Fluminense
# (IBGE / MPRJ), incluindo a Costa Verde de Angra e Paraty.
# Não confundir com toda a região Centro-Sul ou com a Baixada.
SULFLU = frozenset(normal(n) for n in (
    "Angra dos Reis", "Barra do Piraí", "Barra Mansa", "Itatiaia",
    "Paraty", "Parati", "Piraí", "Porto Real", "Pinheiral", "Quatis",
    "Resende", "Rio Claro", "Rio das Flores", "Valença", "Volta Redonda",
))

def filtrar_cidades(nomes):
    """Preserva a ordem e elimina aliases/duplicatas por grafia normalizada."""
    vistas = set()
    saida = []
    for nome in nomes:
        chave = normal(nome)
        if chave and chave not in SULFLU and chave not in vistas:
            saida.append(nome)
            vistas.add(chave)
    return saida

def filtrar_evento(e):
    cidades = filtrar_cidades(e.get("cidades") or [e["local"]])
    if not cidades:
        return None
    return dict(e, cidades=cidades, local=cidades[0])

def validar_recorte(e):
    cidades = e.get("cidades") or [e["local"]]
    if not cidades or normal(e["local"]) in SULFLU or any(normal(n) in SULFLU for n in cidades):
        raise ValueError("Município reservado ao SulFlu no plantão RJ")

def obter(url,params=None):
    r=requests.get(url,params=params,timeout=(10,35),
         headers={"User-Agent":"PlantaoRJ/1.0 (monitor meteorologico publico)"})
    r.raise_for_status()
    if r.url.split("/")[2] != url.split("/")[2]:
        raise ValueError("Redirecionamento não autorizado")
    return r

def avisos_inmet(agora):
    j=obter(INMET).json()
    if not isinstance(j.get("hoje"),list) or not isinstance(j.get("futuro"),list):
        raise ValueError("Lista INMET incompleta")
    ids=set()
    for item in j["hoje"]+j["futuro"]:
        municipios=normal(item.get("municipios",""))
        if re.search(r"\s-\sRJ\s+\(33\d{5}\)",municipios):
            ids.add(str(item["id"]))
    out=[]
    for ident in sorted(ids):
        if not ident.isdigit(): raise ValueError("ID inválido do INMET")
        root=ET.fromstring(obter("https://apiprevmet3.inmet.gov.br/avisos/rss/"+ident).content)
        def top(k):return root.findtext("c:"+k,"",NS)
        if top("status")!="Actual" or top("msgType") not in ("Alert","Update") or top("scope")!="Public":
            continue
        if not top("sender").lower().endswith("@inmet.gov.br"):continue
        emitido=dt.datetime.fromisoformat(top("sent"))
        if not emitido.tzinfo or emitido > agora+dt.timedelta(minutes=5):continue
        for info in root.findall("c:info",NS):
            def field(k):return info.findtext("c:"+k,"",NS)
            if field("language") not in ("pt","pt-BR"):continue
            tipo=TIPOS.get(normal(field("event")))
            if not tipo:continue
            inicio=dt.datetime.fromisoformat(field("onset") or field("effective"))
            fim=dt.datetime.fromisoformat(field("expires"))
            if not inicio.tzinfo or not fim.tzinfo or fim<=agora or inicio>agora+dt.timedelta(hours=24):
                continue
            params={p.findtext("c:valueName","",NS):p.findtext("c:value","",NS)
                    for p in info.findall("c:parameter",NS)}
            municipios_rj=re.findall(
                r"(?:^|,)\s*([^,]+?)\s+-\s+RJ\s+\(\d{7}\)",params.get("Municipios",""))
            cidades=filtrar_cidades([x.strip() for x in municipios_rj])
            url=field("web")
            if not cidades or not url.startswith("https://avisos.inmet.gov.br/"):
                continue
            out.append({"tipo":tipo,"inicio":inicio.isoformat(),"fim":fim.isoformat(),
                        "local":cidades[0],"cidades":cidades,"aviso_id":top("identifier"),
                        "severidade":field("severity"),"evento":field("event"),
                        "url":url,"fonte":"INMET","descricao":field("description")})
    unicos={}
    for x in out:
        k=(x["aviso_id"],x["tipo"],x["inicio"],x["fim"],x["severidade"])
        if k in unicos:
            x=dict(x,cidades=filtrar_cidades(unicos[k]["cidades"]+x["cidades"]))
        unicos[k]=x
    return list(unicos.values())

def horas(resposta,agora):
    hourly=resposta["hourly"]; units=resposta["hourly_units"]
    if units["precipitation"]!="mm" or units["wind_gusts_10m"]!="km/h":
        raise ValueError("Unidades inesperadas")
    first=agora.replace(minute=0,second=0,microsecond=0)+dt.timedelta(hours=1)
    out={}
    for i,raw in enumerate(hourly["time"]):
        h=dt.datetime.fromisoformat(raw).replace(tzinfo=TZ)
        if first<=h<first+dt.timedelta(hours=24):
            x={k:hourly[k][i] for k in ("precipitation","wind_gusts_10m","weather_code")}
            if any(v is None or not math.isfinite(float(v)) or float(v)<0 for v in x.values()):
                raise ValueError("Previsão incompleta")
            out[h]=x
    if len(out)!=24:raise ValueError("Janela horária incompleta")
    return out

def sinais(h):
    resultado=[]
    for instante,r in sorted(h.items()):
        def adicionar(tipo,val,unidade,dur=1):
            resultado.append({"tipo":tipo,"inicio":instante.isoformat(),
                "fim":(instante+dt.timedelta(hours=dur)).isoformat(),
                "valor":round(float(val),1),"unidade":unidade})
        w=int(r["weather_code"])
        if w in (95,96,99):adicionar("temporal",w,"WMO")
        if w in (96,99):adicionar("granizo",w,"WMO")
        if r["wind_gusts_10m"]>=60:adicionar("vento",r["wind_gusts_10m"],"km/h")
        if r["precipitation"]>=20:adicionar("chuva",r["precipitation"],"mm em 1h")
        for n,lim in ((3,30),(24,50)):
            janela=[h.get(instante+dt.timedelta(hours=k)) for k in range(n)]
            if all(janela):
                mm=sum(z["precipitation"] for z in janela)
                if mm>=lim:adicionar("chuva",mm,f"mm em {n}h",n)
    return resultado

def ler_idap(content, agora, municipios):
    """CAP oficial IDAP; só aceita localidades do RJ identificadas por IBGE ou área textual explícita."""
    raiz=ET.fromstring(content)
    alertas=[raiz] if raiz.tag == "{"+NS["c"]+"}alert" else raiz.findall(".//c:alert",NS)
    if not alertas and raiz.tag.split("}")[-1] not in ("feed","rss"):
        raise ValueError("Resposta IDAP não reconhecida")
    saida=[]
    cancelados=set()
    for a in alertas:
        def f(k): return a.findtext("c:"+k,"",NS)
        if f("status")=="Actual" and f("msgType") in ("Cancel","Update"):
            cancelados.update(x.split(",")[1] for x in f("references").split() if len(x.split(","))==3)
    for a in alertas:
        def f(k): return a.findtext("c:"+k,"",NS)
        if f("status")!="Actual" or f("msgType") not in ("Alert","Update") or f("scope")!="Public":
            continue
        if not f("identifier") or f("identifier") in cancelados or not f("sender"): continue
        try: sent=dt.datetime.fromisoformat(f("sent"))
        except ValueError: continue
        if sent.tzinfo is None or sent>agora+dt.timedelta(minutes=5): continue
        for info in a.findall("c:info",NS):
            def v(k): return info.findtext("c:"+k,"",NS)
            if v("language") and not v("language").lower().startswith("pt"): continue
            if "DEFESA CIVIL" not in normal(v("senderName")+" "+f("sender")).replace("_"," ").replace("-"," "): continue
            evento=normal(v("event"))
            if not evento or re.search(r"\b(TESTE|SIMULADO|DEMONSTRACAO|EXERCICIO)\b",evento+" "+normal(v("headline"))): continue
            tipos=(("TORNADO","tornado"),("DESLIZAMENTO","deslizamento"),("MOVIMENTO DE MASSA","deslizamento"),
                   ("ENXURRADA","enxurrada"),("INUNDAC","inundacao"),("TRANSBORDAMENTO","inundacao"),
                   ("ALAGAMENTO","alagamento"),("CICLONE","ciclone"),("GRANIZO","granizo"),
                   ("TEMPESTADE","temporal"),("TEMPORAL","temporal"),("CHUVA","chuva"),
                   ("VENDAVAL","vento"),("VENTO","vento"))
            tipo=next((t for k,t in tipos if k in evento),None)
            if not tipo: continue
            try:
                inicio=dt.datetime.fromisoformat(v("onset") or v("effective") or f("sent"))
                fim=dt.datetime.fromisoformat(v("expires"))
            except ValueError: continue
            if not inicio.tzinfo or not fim.tzinfo or fim<=agora or inicio>=fim or inicio>agora+dt.timedelta(hours=24): continue
            locais=set()
            for area in info.findall("c:area",NS):
                desc=area.findtext("c:areaDesc","",NS).strip()
                for geo in area.findall("c:geocode",NS):
                    chave=normal(geo.findtext("c:valueName","",NS))
                    cod=geo.findtext("c:value","",NS).strip()
                    if ("IBGE" in chave or "MUNICIP" in chave) and cod in municipios:
                        locais.add(municipios[cod])
                # Sem código, só aceitar municípios explicitamente acompanhados de RJ/Rio de Janeiro.
                for parte in re.split(r"[;\n]",desc):
                    for nome in municipios.values():
                        if re.search(r"(?<!\w)"+re.escape(normal(nome))+r"\s*[-/,()]\s*(?:RJ|RIO DE JANEIRO)\b",normal(parte)):
                            locais.add(nome)
            if not locais: continue
            saida.append({"id":"idap:"+f("identifier"),"fonte":"Defesa Civil","url":"https://idap.mdr.gov.br/",
                "tipo":tipo,"evento":v("event"),"severidade":v("severity"),
                "cidades":sorted(locais,key=normal),"inicio":inicio.isoformat(),"fim":fim.isoformat(),
                "emitido_em":sent.isoformat(),"descricao":v("description"),"instrucoes":v("instruction")})
    return saida


def avisos_defesa(agora):
    cadastro={str(m['id']):m['nome'] for m in obter("https://servicodados.ibge.gov.br/api/v1/localidades/estados/33/municipios").json()}
    if len(cadastro)!=92 or len(filtrar_cidades(cadastro.values()))!=78:
        raise ValueError("Cadastro IBGE RJ incompleto")
    resultado=[]
    for a in ler_idap(obter(IDAP).content,agora,cadastro):
        evento = filtrar_evento(dict(a, local=a["cidades"][0], aviso_id=a["id"]))
        if evento: resultado.append(evento)
    return resultado

def verificar():
    agora=dt.datetime.now(TZ)
    try:
        dc=avisos_defesa(agora)
        defesa="ok"
    except Exception as exc:
        dc=[]
        defesa="indisponivel:"+type(exc).__name__
    try:
        inmet=avisos_inmet(agora)
        situacao_inmet="ok"
    except Exception as exc:
        inmet=[]
        situacao_inmet="indisponivel:"+type(exc).__name__
    oficiais,_motivo_politica=_pol_oficiais(dc+inmet,agora)
    # Um aviso oficial é suficiente. Consultar ambas as fontes, sem exigir modelos.
    if oficiais:
        niveis={"Extreme":3,"Severe":2,"Moderate":1,"Minor":0}
        oficiais.sort(key=lambda a:(-niveis.get(a["severidade"],0),a["inicio"],a["fonte"]))
        from alerta_amanha import completar      # opcional: sem ele o alerta sai igual
        oficiais=completar([f for e in oficiais if (f:=filtrar_evento(e))],agora,
                           [{"name":n,"latitude":a,"longitude":o} for n,a,o in REGIOES])
        return salvar_relatorio(agora,oficiais,oficiais,defesa,[],situacao_inmet)
    if defesa!="ok" or situacao_inmet!="ok":
        raise RuntimeError("Não foi possível verificar integralmente as fontes oficiais: "+defesa+" / "+situacao_inmet)
    respostas=[]
    for modelo in MODELOS:
        params={"latitude":",".join(str(c[1]) for c in REGIOES),
                "longitude":",".join(str(c[2]) for c in REGIOES),
                "hourly":"precipitation,wind_gusts_10m,weather_code",
                "models":modelo,"timezone":"America/Sao_Paulo",
                "forecast_days":3,"wind_speed_unit":"kmh",
                "precipitation_unit":"mm"}
        j=obter(API,params).json()
        if not isinstance(j,list) or len(j)!=len(REGIOES):
            raise ValueError("Cobertura de modelos incompleta")
        respostas.append(j)
    eventos=[]
    for i,(local,_,_) in enumerate(REGIOES):
        aa,bb=[sinais(horas(respostas[k][i],agora)) for k in range(2)]
        for e in aa:
            pares=[b for b in bb if b["tipo"]==e["tipo"] and b["unidade"]==e["unidade"]
                    and max(e["inicio"],b["inicio"])<min(e["fim"],b["fim"])]
            if pares:
                b=max(pares,key=lambda x:x["valor"])
                eventos.append(dict(e,local=local,fonte="ICON + GFS",
                                    valor=min(e["valor"],b["valor"])))
    eventos.sort(key=lambda e:(-PRIORIDADE[e["tipo"]],-e["valor"],e["inicio"]))
    eventos=_pol_modelos(eventos,agora)
    return salvar_relatorio(agora,eventos,oficiais,defesa,list(MODELOS),situacao_inmet)

def salvar_relatorio(agora,eventos,oficiais,defesa,modelos,inmet="ok"):
    eventos = [f for e in eventos if (f := filtrar_evento(e)) is not None]
    oficiais = [f for e in oficiais if (f := filtrar_evento(e)) is not None]
    rel={"emitido_em":agora.isoformat(),"data":agora.date().isoformat(),
         "canal":"@previsaorj","eventos":eventos,"publicar":bool(eventos),
         "avisos_oficiais":oficiais,"modelos":modelos,
         "defesa_civil_http":defesa,"inmet_http":inmet,
         "cidades_consultadas_oficiais":78,"cidades_consultadas_modelos":len(REGIOES) if modelos else 0}
    p=Path("output/plantao_rj/consulta.json")
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(rel,ensure_ascii=False,indent=2))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:
            f.write("publicar="+str(rel["publicar"]).lower()+"\n")
    print(json.dumps({"publicar":rel["publicar"],"eventos":len(eventos),
        "avisos":len(oficiais),"defesa_civil":defesa}))
    return rel

if __name__=="__main__":
    rel=verificar()
    if rel["publicar"]:
        from plantao_rj.cemaden_contexto import consultar
        rel["cemaden_regional"]=consultar(dt.datetime.now(TZ))
        Path("output/plantao_rj/consulta.json").write_text(json.dumps(rel,ensure_ascii=False,indent=2),encoding="utf-8")

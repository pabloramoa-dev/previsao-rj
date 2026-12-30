"""Publicação independente RJ: Meta Graph, Reel + Story, limite absoluto de uma edição por dia."""
import argparse
import json
import os
import re
import time
from datetime import datetime,timedelta
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo
import localizacao_capital
import requests

BASE_OUT=Path("output/plantao_rj")
STATE=Path("data/plantao_rj_publicacoes.json")
TZ=ZoneInfo("America/Sao_Paulo")

def _create_with_retry(url, **kwargs):
    """Retry container creation only; never retry media_publish blindly."""
    for attempt in range(5):
        response = requests.post(url, **kwargs)
        try:
            error = response.json().get("error", {})
        except (ValueError, AttributeError):
            error = {}
        code = error.get("code")
        auth = response.status_code in (401, 403) or code in (10, 102, 190, 200, 3)
        transient = response.status_code in (429, 500, 502, 503, 504) or code in (1, 2, 4, 17, 32, 613)
        if auth or not transient or attempt == 4:
            return response
        time.sleep((5, 15, 30, 60)[attempt])

def api_obj(resp):
    try:data=resp.json()
    except ValueError:raise RuntimeError("Meta não respondeu com JSON")
    if not resp.ok or "error" in data:
        err=data.get("error",{})
        raise RuntimeError("Meta: "+str(err.get("message",resp.status_code))[:180])
    return data

def publicar(url):
    u=urlparse(url)
    repo=os.environ.get("GITHUB_REPOSITORY","")
    if u.scheme!="https" or u.netloc!="github.com" or not u.path.startswith("/"+repo+"/releases/download/"):
        raise ValueError("URL de mídia não pertence ao release deste repositório")
    rel=json.loads((BASE_OUT/"consulta.json").read_text(encoding="utf-8"))
    agora=datetime.now(TZ)
    emitido=datetime.fromisoformat(rel["emitido_em"])
    if not rel["publicar"] or not rel["eventos"] or not timedelta(0)<=agora-emitido<=timedelta(hours=2):
        raise ValueError("Relatório ausente, não aprovado ou vencido")
    from plantao_rj.renderizar import fresh
    e=fresh(rel)
    from plantao_rj.coletar import validar_recorte
    validar_recorte(e)
    manifesto=json.loads((BASE_OUT/"manifesto.json").read_text(encoding="utf-8"))
    if manifesto.get("motor") not in ("HyperFrames","3D") or manifesto.get("personagens")!=["bia","bira"] or manifesto.get("cidades")!=e.get("cidades"):
        raise ValueError("Manifesto não corresponde ao alerta regional validado")
    if manifesto.get("aviso_id")!=e.get("aviso_id") or manifesto.get("avisos",[])!=e.get("avisos",[]):
        raise ValueError("Manifesto não representa todos os avisos validados")
    if datetime.fromisoformat(e["fim"])<=agora:raise ValueError("Aviso expirado")
    if e["tipo"]=="ciclone" and e.get("fonte") not in ("INMET","Defesa Civil"):raise ValueError("Ciclone sem fonte oficial")
    from src.previsao_rj.publish.policy import limpar_legenda
    legenda=limpar_legenda((BASE_OUT/"LEGENDA.txt").read_text(encoding="utf-8"))
    if "@previsaorj" not in legenda:
        legenda += "\n@previsaorj"
    if not legenda or len(legenda)>2200 or "@previsaorj" not in legenda:
        raise ValueError("Legenda inválida")
    token=os.environ.get("IG_ACCESS_TOKEN","").strip()
    uid=os.environ.get("IG_USER_ID","").strip()
    if not uid.isdecimal() or not token:raise ValueError("Secrets IG indisponíveis")
    versao=os.environ.get("META_GRAPH_VERSION","v26.0")
    if not re.fullmatch(r"v\d+\.\d+",versao):raise ValueError("Versão da API inválida")
    host="graph.instagram.com"  # mesmo endpoint do publicador regular validado
    base=f"https://{host}/{versao}"
    header={"Authorization":"Bearer "+token}
    def get(path,fields):
        return api_obj(requests.get(f"{base}/{path}",params={"fields":fields,"access_token":token},timeout=35))
    def post(path,form):
        send = _create_with_retry if path.endswith("/media") else requests.post
        return api_obj(send(f"{base}/{path}",data={**form,"access_token":token},timeout=80))
    conta=get(uid,"id,username")
    if conta.get("username","").casefold()!="previsaorj":
        raise ValueError("Conta da Meta não corresponde a @previsaorj")
    from plantao_rj.limite_diario import reservar, dia_local, conferir_dia
    STATE.parent.mkdir(parents=True,exist_ok=True)
    estado=json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    agora=datetime.now(TZ)
    dia=dia_local(agora)
    if rel.get("data") != dia:
        raise ValueError("Relatório não pertence ao dia local da publicação")
    if not reservar(estado, agora, uid):
        return
    chave=dia+":resumo-diario"
    registro=estado.setdefault(chave,{"reservado_em":agora.isoformat(),"aviso_id":e.get("aviso_id")})
    def salvar():
        t=STATE.with_suffix(".tmp")
        t.write_text(json.dumps(estado,ensure_ascii=False,indent=2),encoding="utf-8")
        t.replace(STATE)
    salvar()
    for tipo in ("REELS","STORIES"):
        conferir_dia(dia)
        if registro.get(tipo):
            print(tipo,"já publicado:",registro[tipo]);continue
        ck=tipo+"_container"
        if not registro.get(ck):
            req={"media_type":tipo,"video_url":url}
            if tipo=="REELS":req.update(caption=legenda,share_to_feed="true",is_ai_generated="true",cover_url=url.rsplit("/",1)[0]+"/CAPA.jpg")
            registro[ck]=str(localizacao_capital.criar(lambda c: post(uid+"/media",c),req)["id"])
            salvar()
        cid=registro[ck]
        for tentativa in range(75):
            status=get(cid,"status_code").get("status_code")
            if status=="FINISHED":break
            if status=="PUBLISHED":
                registro[tipo]={"container_publicado":cid}
                salvar()
                break
            if status in ("ERROR","EXPIRED"):raise RuntimeError("Meta "+tipo+": "+status)
            time.sleep(5)
        else:raise TimeoutError("Meta não processou "+tipo)
        if registro.get(tipo):continue
        conferir_dia(dia)
        result=post(uid+"/media_publish",{"creation_id":cid})
        mid=str(result.get("id",""))
        if not mid:raise RuntimeError("Meta não retornou media_id")
        registro[tipo]=mid
        salvar()
        print(tipo,"media_id",mid)
    # Complementos só quando a legenda não comportar a associação completa.
    complementos=BASE_OUT/"COMENTARIOS_PREVIA.json"
    if complementos.exists():
        mensagens=json.loads(complementos.read_text(encoding="utf-8"))
        if mensagens:
            mid=registro.get("REELS")
            if not isinstance(mid,str):
                raise RuntimeError("Não foi possível identificar Reel para os complementos")
            for i,mensagem in enumerate(mensagens,1):
                ck=f"comentario_{i}"
                if registro.get(ck): continue
                retorno=post(mid+"/comments",{"message":f"{i}/{len(mensagens)} — "+mensagem})
                registro[ck]=str(retorno["id"])
                salvar()
    print("RESULTADO",json.dumps(registro,ensure_ascii=False))

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--url",required=True)
    args=ap.parse_args()
    publicar(args.url)

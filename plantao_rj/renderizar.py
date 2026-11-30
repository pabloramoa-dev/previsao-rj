"""Plantão com o elenco original do RJ, no mesmo estúdio HyperFrames do SulFlu.
Sem fallback para cartões estáticos. O MP4 final alterna Bia e Bira."""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

OUT = Path("output/plantao_rj").resolve()
ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo("America/Sao_Paulo")
TITULOS = {"ciclone":"AVISO DE CICLONE", "granizo":"RISCO DE GRANIZO",
           "temporal":"RISCO DE TEMPORAL", "chuva":"CHUVA INTENSA", "vento":"VENTOS FORTES"}
NIVEIS = {"Moderate": "AMARELO · PERIGO POTENCIAL", "Severe": "LARANJA · PERIGO",
          "Extreme": "VERMELHO · GRANDE PERIGO", "Minor": "AVISO OFICIAL"}

def fresh(rel):
    agora = datetime.now(TZ)
    if not timedelta(0) <= agora - datetime.fromisoformat(rel["emitido_em"]) <= timedelta(hours=2):
        raise ValueError("Consulta antiga")
    if not rel.get("publicar") or not rel.get("eventos"):
        raise ValueError("Sem evidência meteorológica")
    oficiais = [e for e in rel["eventos"] if e.get("fonte") in ("INMET","Defesa Civil")]
    if oficiais:
        return consolidar(oficiais, agora)
    e = rel["eventos"][0]
    if datetime.fromisoformat(e["fim"]) <= agora:
        raise ValueError("Aviso expirado")
    if e["tipo"] == "ciclone" and e.get("fonte") not in ("INMET","Defesa Civil"):
        raise ValueError("Ciclone sem fonte oficial")
    return e

def consolidar(eventos, agora):
    """Consolidação oficial sem perder município, fonte, severidade ou validade."""
    import hashlib
    from plantao_rj.coletar import filtrar_cidades, validar_recorte, normal
    niveis={"Extreme":3,"Severe":2,"Moderate":1,"Minor":0}
    avisos=[]
    for e in eventos:
        validar_recorte(e)
        if datetime.fromisoformat(e["fim"])<=agora:
            raise ValueError("Aviso oficial expirou; atualizar consulta")
        if e.get("severidade") not in niveis or not e.get("url"):
            raise ValueError("Aviso oficial sem severidade ou fonte verificável")
        avisos.append(e)
    cidades=sorted(filtrar_cidades([n for e in avisos for n in e["cidades"]]),key=normal)
    if not cidades: raise ValueError("Nenhum município elegível")
    avisos.sort(key=lambda e:(-niveis[e["severidade"]],e["tipo"],e["fim"],e["fonte"],str(e.get("aviso_id"))))
    identidade=[(e["fonte"],str(e.get("aviso_id")),e["tipo"],e["severidade"],e["inicio"],e["fim"],sorted(normal(n) for n in e["cidades"])) for e in avisos]
    chave=hashlib.sha256(json.dumps(identidade,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:24]
    return dict(avisos[0],tipo="consolidado",local=cidades[0],cidades=cidades,
        fonte=" + ".join(sorted({e["fonte"] for e in avisos})),aviso_id="consolidado:"+chave,
        inicio=min(e["inicio"] for e in avisos),fim=min(e["fim"] for e in avisos),avisos=avisos)

def horario(iso):
    """Data de validade para a narração, sem hora nem minutos."""
    d = datetime.fromisoformat(iso).astimezone(TZ)
    return f"dia {d.day} do {d.month}"

def validade_precisa(iso):
    return datetime.fromisoformat(iso).astimezone(TZ).strftime("%d/%m %H:%M")

def roteiro(rel, e):
    from plantao_rj.coletar import validar_recorte, normal, SULFLU
    validar_recorte(e)
    if e.get("avisos"):
        return roteiro_consolidado(rel,e)
    oficial = e.get("fonte") in ("INMET","Defesa Civil")
    cidades = list(dict.fromkeys(e.get("cidades") or ([] if oficial else [e["local"]])))
    if not cidades or (oficial and not e.get("url")):
        raise ValueError("Aviso sem municípios oficiais")
    nivel = NIVEIS.get(e.get("severidade")) if oficial else "PREVISÃO ICON + GFS"
    if not nivel:
        raise ValueError("Severidade oficial desconhecida")
    titulo = e["evento"].upper() if oficial else TITULOS[e["tipo"]]
    fonte = e["fonte"] if oficial else "ICON + GFS"
    url = e["url"] if oficial else "https://open-meteo.com/"
    inicio, fim = [datetime.fromisoformat(e[k]).astimezone(TZ) for k in ("inicio", "fim")]
    periodo = f"{inicio:%d/%m %H:%M} — {fim:%d/%m %H:%M}"
    def beat(fala, titulo_card, detalhe):
        return {"tipo":"alerta","fala":fala,"legenda":fala,
                "dados":{"titulo":titulo_card,"detalhe":detalhe}}
    abertura = f"{titulo.capitalize()} no Rio de Janeiro! " + (
        f"Aviso {nivel.split(' · ')[0].lower()} de {fonte}. " if oficial else "Risco previsto por dois modelos. ")
    if len(cidades)>10:
        abertura += f"{len(cidades)} municípios sob atenção."
        bia = [beat(abertura,titulo,f"{len(cidades)} municípios")]
    else:
        abertura += f"Locais sob atenção: {', '.join(cidades[:3])}."
        bia = [beat(abertura,titulo," · ".join(cidades[:3]))]
        for i in range(3,len(cidades),4):
            grupo=cidades[i:i+4]
            bia.append(beat("Também em "+", ".join(grupo)+".", "LOCAIS EM ALERTA"," · ".join(grupo)))
    bira = [beat(f"Válido até {horario(e['fim'])}.",
                 "VALIDADE", periodo)]
    if oficial:
        descricao = re.sub(r"<[^>]+>", " ", e.get("descricao", ""))
        descricao = re.sub(r"\s+", " ", descricao).strip()
        # Extrair as faixas publicadas, sem atribuir valores típicos ao aviso.
        chuva = re.search(r"(?i)chuva\s+(?:entre|de|até)\s+\d+(?:[,.]\d+)?(?:\s*(?:a|e|[-–])\s*\d+(?:[,.]\d+)?)?\s*mm/(?:h|dia)(?:\s+ou\s+(?:até\s+)?\d+(?:[,.]\d+)?(?:\s*(?:a|e|[-–])\s*\d+(?:[,.]\d+)?)?\s*mm/dia)?", descricao)
        vento = re.search(r"(?i)(?:ventos intensos|rajadas(?: de vento)?)\s*\(\s*\d+(?:[,.]\d+)?(?:\s*[-–a]\s*\d+(?:[,.]\d+)?)?\s*km/h\s*\)", descricao)
        for m, card in ((chuva, "VOLUME DE CHUVA"), (vento, "VENTOS")):
            if m:
                detalhe = m.group(0).strip()
                fala = re.sub(r"mm/h", "milímetros por hora", detalhe, flags=re.I)
                fala = re.sub(r"mm/dia", "milímetros por dia", fala, flags=re.I)
                fala = re.sub(r"km/h", "quilômetros por hora", fala, flags=re.I)
                fala = re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", " a ", fala)
                bira.append(beat(fala + ".", card, detalhe))
    elif e["tipo"] in ("chuva", "vento"):
        unidade = str(e["unidade"]).replace("km/h", "quilômetros por hora").replace("mm", "milímetros")
        bira.append(beat(f"Os modelos apontam pelo menos {e['valor']:g} {unidade}.",
                         titulo, f"{e['valor']:g} {e['unidade']}"))
    # Não repetir texto livre que possa citar cidades de outro canal.
    # As instruções completas permanecem no aviso oficial.
    bira.append(beat("É risco previsto, não ocorrência confirmada. Evite vias alagadas e acompanhe a Defesa Civil.",
                     "ORIENTAÇÕES", "Evite vias alagadas"))
    bira.append(beat("Em emergência, Defesa Civil um nove nove, Bombeiros um nove três. Compartilhe com quem mora nessas localidades.",
                     "DEFESA CIVIL 199", "BOMBEIROS 193"))
    legenda = (f"PLANTÃO METEOROLÓGICO — PREVISÃO RJ\n{titulo} | {nivel}\n"
               f"Validade: {periodo}\nMunicípios: {', '.join(cidades)}\n"
               f"Fonte: {fonte} — {url}\nRisco previsto, não ocorrência confirmada. "
               "Defesa Civil 199 | Bombeiros 193.\n@previsaorj #AlertaMeteorologico")
    if len(legenda)>2200:
        legenda = (f"PLANTÃO METEOROLÓGICO — PREVISÃO RJ\n{titulo} | {nivel}\n"
                   f"Validade: {periodo}\nMunicípios no vídeo e na fonte oficial: {url}\n"
                   "Defesa Civil 199 | Bombeiros 193.\n@previsaorj #AlertaMeteorologico")
    # Trava também a narração, os cartões e a legenda antes de renderizar.
    texto = normal(json.dumps([bia, bira, legenda], ensure_ascii=False))
    for nome in SULFLU:
        if re.search(r"(?<!\w)" + re.escape(nome) + r"(?!\w)", texto):
            raise ValueError("Localidade do SulFlu presente no roteiro RJ: " + nome)
    return bia, bira, legenda, nivel, fonte

def roteiro_consolidado(rel,e):
    from plantao_rj.coletar import normal, filtrar_cidades, SULFLU
    cidades=e["cidades"]
    total=len(cidades)
    resumo=f"{total} município"+("s" if total!=1 else "")
    nivel=NIVEIS[e["severidade"]]
    fonte=e["fonte"]
    def beat(fala,titulo,detalhe):
        return {"tipo":"alerta","fala":fala,"legenda":fala,
                "dados":{"titulo":titulo,"detalhe":detalhe}}
    abertura=(f"Atenção! Avisos meteorológicos oficiais para {resumo} no estado do Rio de Janeiro." if total>10 else "Atenção! Avisos meteorológicos oficiais no estado do Rio de Janeiro.")
    bia=[beat(abertura+" Fonte: "+fonte.replace(" + "," e ")+".",
              "ALERTA METEOROLÓGICO",resumo if total>10 else "AVISOS OFICIAIS")]
    bira=[]
    grupos={}
    for a in e["avisos"]:
        k=(normal(a["evento"]),a["severidade"])
        grupos.setdefault(k,[]).append(a)
    detalhes=[]
    for (_,severidade),avisos in sorted(grupos.items(),key=lambda item:-{"Extreme":3,"Severe":2,"Moderate":1}.get(item[0][1],0)):
        evento=avisos[0]["evento"].strip()
        nomes=sorted(filtrar_cidades([n for a in avisos for n in a["cidades"]]),key=normal)
        quantidade=len(nomes)
        contagem=f"{quantidade} município"+("s" if quantidade!=1 else "")
        grau=NIVEIS[severidade].split(" · ")[0]
        fontes=" e ".join(sorted({a["fonte"] for a in avisos}))
        fim=min(a["fim"] for a in avisos)
        ultimo=max(a["fim"] for a in avisos)
        validade=(f"Válido até {horario(fim)}." if horario(fim)==horario(ultimo) else f"Os avisos vencem entre {horario(fim)} e {horario(ultimo)}.")
        complemento=f" Fonte: {fontes}. "+validade
        destino=bia if len(bia)<=len(bira)+1 else bira
        if quantidade<=10:
            for i in range(0,quantidade,4):
                parte=nomes[i:i+4]
                lista=", ".join(parte[:-1])+" e "+parte[-1] if len(parte)>1 else parte[0]
                prefixo=f"{evento.capitalize()}, nível {grau.lower()}: " if i==0 else "Também em "
                fala=prefixo+lista+"."
                if i+4>=quantidade:
                    fala+=complemento
                destino.append(beat(fala,evento,f"{grau} · "+" · ".join(parte)))
        else:
            destino.append(beat(f"{evento.capitalize()}, nível {grau.lower()}, em {contagem}."+complemento,evento,f"{grau} · {contagem}"))
        detalhes.append(f"{evento} | {grau} | "+(", ".join(nomes) if quantidade<=10 else contagem)+f" | {fontes} | até {validade_precisa(fim)}"+(f" a {validade_precisa(ultimo)}" if fim!=ultimo else ""))
    # Se o grupo contém muitas cidades, todas permanecem no manifesto e na legenda.

    bira.append(beat("São avisos de risco, não confirmação de ocorrência. Evite vias alagadas e acompanhe as orientações da Defesa Civil. Em emergência, ligue um nove nove ou um nove três.","ORIENTAÇÕES","DEFESA CIVIL 199 · BOMBEIROS 193"))
    legenda=f"PLANTÃO METEOROLÓGICO — PREVISÃO RJ\n{resumo if total>10 else 'Avisos oficiais'}.\n"+ "\n".join(detalhes)+"\nMunicípios: "+", ".join(cidades)+"\nFontes: "+", ".join(sorted({a["url"] for a in e["avisos"]}))+"\nDefesa Civil 199 | Bombeiros 193.\n@previsaorj #AlertaMeteorologico"
    if len(legenda)>2200:
        legenda=f"PLANTÃO METEOROLÓGICO — PREVISÃO RJ\n{resumo if total>10 else 'Avisos oficiais'}.\nMunicípios: "+", ".join(cidades)+"\nConsulte os avisos e as validades em https://idap.mdr.gov.br/ e https://avisos.inmet.gov.br/\nDefesa Civil 199 | Bombeiros 193.\n@previsaorj #AlertaMeteorologico"
    if len(legenda)>2200: raise ValueError("Legenda excede limite")
    texto=normal(json.dumps([bia,bira,legenda],ensure_ascii=False))
    for nome in SULFLU:
        if re.search(r"(?<!\w)"+re.escape(nome)+r"(?!\w)",texto):
            raise ValueError("Localidade SulFlu no roteiro: "+nome)
    return bia,bira,legenda,nivel,fonte

def main():
    rel = json.loads((OUT/"consulta.json").read_text())
    e = fresh(rel)
    bia, bira, legenda, nivel, fonte = roteiro(rel, e)
    (OUT/"LEGENDA.txt").write_text(legenda, encoding="utf-8")
    sys.path.insert(0, str(ROOT/"hyperframes"))
    import gerar_hf as hf
    import compor
    from src.previsao_rj.editorial import formats, duracao
    # Isolado neste processo: os Reels normais continuam usando seu roteiro.
    duracao.cortar_para_janela = lambda beats, durations: (beats, [])
    original = compor.compor
    original_ticker = compor.ticker
    compor.ticker = lambda p: ('<div class="tk-faixa"><div class="tk-rot">ALERTA</div>'
        '<div class="tk-janela"><div id="tk-trilho">DEFESA CIVIL 199 • BOMBEIROS 193 • '
        + compor.esc(fonte) + ' • @PREVISAORJ</div></div></div>')
    def compor_alerta(p):
        p["ceu"] = "tempestade"
        p["cidades"] = []
        html = original(p).replace(">PREVISÃO</div>", ">ALERTA</div>")
        # Vermelho editorial; a faixa mantém a classificação oficial explícita.
        html = html.replace("<div class=\"al-carimbo\" data-layout-allow-overlap=\"true\"><span>ATENÇÃO</span>",
                            '<div class="al-carimbo" data-layout-allow-overlap="true"><span>'+compor.esc(nivel)+'</span>')
        html = html.replace("</style>", """
.al-titulo {font-size:92px;top:455px;left:65px;right:130px;}
.al-det {top:570px;left:65px;right:130px;}
.al-det span {font-size:43px;max-width:820px;line-height:1.15;padding:12px 24px;overflow-wrap:break-word;}
.al-carimbo {top:780px;right:100px;}
.al-carimbo span {font-size:43px;max-width:850px;text-align:center;}
.bc-faixa {background:#d63a2f;}
</style>""")
        return html
    compor.compor = compor_alerta
    os.environ["PREVISAO_RJ_HORA_ALVO"] = str(datetime.now(TZ).hour)
    bloco = {"date":rel["data"],"locations":[]}
    snap = {"forecast":{"today":bloco,"tomorrow":bloco}}
    partes = []
    for personagem, beats in (("bia", bia), ("bira", bira)):
        formats.prepare = lambda *args, **kwargs: {"beats":beats}
        p = OUT/f"{personagem}.mp4"
        pacote, batidas, segs, work = hf.preparar(personagem, p, snap, "rio_antes_de_sair")
        hf.renderizar(p, pacote)
        partes.append(p)
    lista = OUT/"partes.txt"
    lista.write_text("".join(f"file '{p.name}'\n" for p in partes), encoding="utf-8")
    final = OUT/"ALERTA.mp4"
    hf.run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",lista,
            "-c","copy","-movflags","+faststart",final])
    hf.run(["ffmpeg","-y","-v","error","-ss","1.6","-i",final,"-frames:v","1","-q:v","2",OUT/"CAPA.jpg"])
    probe = json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(final)]))
    v = [s for s in probe["streams"] if s["codec_type"]=="video"]
    a = [s for s in probe["streams"] if s["codec_type"]=="audio"]
    if len(v)!=1 or not a or (v[0]["width"],v[0]["height"])!=(1080,1920) or not (OUT/"CAPA.jpg").is_file():
        raise RuntimeError("QA final: vídeo, áudio ou capa incompletos")
    (OUT/"manifesto.json").write_text(json.dumps({"motor":"HyperFrames","personagens":["bia","bira"],
        "duracao_s":float(probe["format"]["duration"]),"nivel":nivel,"fonte":fonte,
        "cidades":e.get("cidades",[e["local"]]),"aviso_id":e.get("aviso_id"),
        "avisos":e.get("avisos",[])}, ensure_ascii=False, indent=2))
    print("Plantão HyperFrames Bia + Bira:", final)

if __name__ == "__main__":
    main()

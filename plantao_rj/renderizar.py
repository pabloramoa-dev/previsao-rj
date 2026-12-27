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
    maior=max(niveis[e["severidade"]] for e in avisos)
    avisos=[e for e in avisos if niveis[e["severidade"]]==maior]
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

def validade_fala(avisos):
    """Resume datas locais iguais sem repetir início e fim."""
    inicios={datetime.fromisoformat(a["inicio"]).astimezone(TZ).date() for a in avisos}
    fins=sorted({datetime.fromisoformat(a["fim"]).astimezone(TZ).date() for a in avisos})
    dia=lambda d:f"dia {d.day} do {d.month}"
    if len(inicios)==len(fins)==1 and next(iter(inicios))==fins[0]:
        return "Válido para o "+dia(fins[0])
    return "Até "+dia(fins[0]) if len(fins)==1 else "Validades entre "+dia(fins[0])+" e "+dia(fins[-1])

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
    from fontes_reserva import rotulo_modelos
    fonte = e["fonte"] if oficial else rotulo_modelos()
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
            bia.append(beat("Em "+", ".join(grupo)+".", "LOCAIS EM ALERTA"," · ".join(grupo)))
    bira = [beat(validade_fala([e])+".",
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
    bira.append(beat("Em emergência, Defesa Civil um nove nove, Bombeiros um nove três. Digite aqui o nome da sua cidade ou do seu bairro que eu te falo a previsão.",
                     "DEFESA CIVIL 199", "BOMBEIROS 193"))
    legenda = (f"PLANTÃO METEOROLÓGICO — PREVISÃO RJ\n{titulo} | {nivel}\n"
               f"Validade: {periodo}\nMunicípios: {', '.join(cidades)}\n"
               f"Fonte: {fonte} — {url}\nRisco previsto, não ocorrência confirmada. "
               "Defesa Civil 199 | Bombeiros 193.\n@previsaorj")
    if len(legenda)>2200:
        legenda = (f"PLANTÃO METEOROLÓGICO — PREVISÃO RJ\n{titulo} | {nivel}\n"
                   f"Validade: {periodo}\nMunicípios no vídeo e na fonte oficial: {url}\n"
                   "Defesa Civil 199 | Bombeiros 193.\n@previsaorj")
    # Trava também a narração, os cartões e a legenda antes de renderizar.
    texto = normal(json.dumps([bia, bira, legenda], ensure_ascii=False))
    for nome in SULFLU:
        if re.search(r"(?<!\w)" + re.escape(nome) + r"(?!\w)", texto):
            raise ValueError("Localidade do SulFlu presente no roteiro RJ: " + nome)
    return bia, bira, legenda, nivel, fonte

def roteiro_consolidado(rel,e):
    from plantao_rj.coletar import normal, filtrar_cidades, SULFLU
    cidades=e["cidades"]
    prioridade={normal(n):i for i,n in enumerate(["Rio de Janeiro","São Gonçalo","Duque de Caxias","Nova Iguaçu","Niterói","Belford Roxo","São João de Meriti","Petrópolis","Magé","Itaboraí","Cabo Frio","Maricá","Teresópolis","Campos dos Goytacazes"])}
    principais=sorted(cidades,key=lambda n:(prioridade.get(normal(n),len(prioridade)),normal(n)))[:10]
    narrados=set()
    nivel=NIVEIS[e["severidade"]]
    fonte=e["fonte"]
    ordem={"Extreme":3,"Severe":2,"Moderate":1,"Minor":0}
    grupos={}
    for a in e["avisos"]:
        grupos.setdefault((normal(a["evento"]),a["severidade"]),[]).append(a)
    grupos=sorted(grupos.items(),key=lambda item:-ordem.get(item[0][1],0))
    fontes_grupos=[tuple(sorted({a["fonte"] for a in v})) for _,v in grupos]
    fonte_comum=len(set(fontes_grupos))==1
    datas={validade_fala(v) for _,v in grupos}
    validade_comum=len(datas)==1
    bia,bira=[],[]
    sequencia=0
    def add(destino,fala,titulo,detalhe,grau="",tema=""):
        nonlocal sequencia
        destino.append({"tipo":"alerta","fala":fala,"legenda":fala,"ordem_alerta":sequencia,
                        "dados":{"titulo":titulo,"detalhe":detalhe,"grau_alerta":grau,"tema":tema}})
        sequencia+=1
    detalhes=[]
    temas={"inundacao":"inundacao","alagamento":"inundacao","enxurrada":"inundacao",
           "chuva":"chuva","temporal":"temporal","granizo":"granizo","vento":"vento","ciclone":"ciclone","calor":"calor"}
    for idx,((_,severidade),avisos) in enumerate(grupos):
        evento=avisos[0]["evento"].strip()
        nomes=sorted(filtrar_cidades([n for a in avisos for n in a["cidades"]]),key=normal)
        selecionados=[n for n in principais if n in nomes and n not in narrados]
        narrados.update(selecionados)
        quantidade=len(nomes)
        grau=NIVEIS[severidade].split(" · ")[0]
        rotulo=("nível "+grau.lower()) if severidade!="Minor" else "aviso oficial"
        fontes=" e ".join(fontes_grupos[idx])
        fim=min(a["fim"] for a in avisos)
        ultimo=max(a["fim"] for a in avisos)
        validade=validade_fala(avisos)+"."
        complemento=("" if fonte_comum else " Fonte: "+fontes+".")+("" if validade_comum else " "+validade)
        destino=bia if idx%2==0 else bira
        prefixo=("Atenção, Rio de Janeiro! " if idx==0 else "")+evento.capitalize()+(f", {rotulo}" if not bia and not bira else "")
        tema=temas.get(avisos[0]["tipo"],"")
        if selecionados:
            for i in range(0,len(selecionados),4):
                parte=selecionados[i:i+4]
                lista=", ".join(parte[:-1])+" e "+parte[-1] if len(parte)>1 else parte[0]
                fala=(prefixo+": " if i==0 else "Em ")+lista+"."
                if i+4>=len(selecionados): fala+=complemento
                add(destino,fala,evento," · ".join(parte),grau,tema)
        detalhes.append(f"{evento} | {grau} | "+(", ".join(nomes) if quantidade<=10 else f"{quantidade} municípios")+f" | {fontes} | até {validade_precisa(fim)}"+(f" a {validade_precisa(ultimo)}" if fim!=ultimo else ""))
    # Fonte e validade comuns aparecem uma única vez; quando divergentes, cada
    # grupo mantém sua identificação. Não eliminar nenhum risco para cortar tempo.
    destino=bira if len(grupos)%2 else bia
    fechamento=("Fonte: "+fonte.replace(" + "," e ")+". " if fonte_comum else "")
    if validade_comum: fechamento+=next(iter(datas))+". "
    tipos={a["tipo"] for a in e["avisos"]}
    orientacoes=[]
    if tipos & {"inundacao","alagamento","enxurrada","chuva","temporal"}: orientacoes.append("Não atravesse áreas alagadas.")
    if tipos & {"vento","granizo","ciclone","tornado","temporal"}: orientacoes.append("Procure abrigo seguro.")
    if "deslizamento" in tipos: orientacoes.append("Afaste-se de encostas sob risco.")
    if "calor" in tipos: orientacoes.append("Beba água e evite o sol forte.")
    if not orientacoes: orientacoes.append("Siga as orientações oficiais.")
    fechamento+=" ".join(orientacoes)+" Emergência: Defesa Civil um nove nove, Bombeiros um nove três. Digite aqui o nome da sua cidade ou do seu bairro que eu te falo a previsão."
    add(destino,fechamento,"ORIENTAÇÕES","DEFESA CIVIL 199 · BOMBEIROS 193")
    resumo=f"{len(cidades)} municípios" if len(cidades)>10 else "Avisos oficiais"
    urls=", ".join(sorted({a["url"] for a in e["avisos"]}))
    legenda=f"PLANTÃO METEOROLÓGICO — PREVISÃO RJ\n{resumo}.\n"+"\n".join(detalhes)+"\nMunicípios: "+", ".join(cidades)+"\nFontes: "+urls+"\nDefesa Civil 199 | Bombeiros 193.\n@previsaorj"
    if len(legenda)>2200:
        legenda=f"PLANTÃO METEOROLÓGICO — PREVISÃO RJ\n{resumo}.\n"+"\n".join(detalhes)+"\nFontes e horários completos: https://idap.mdr.gov.br/ e https://avisos.inmet.gov.br/\nDefesa Civil 199 | Bombeiros 193.\n@previsaorj"
    if len(legenda)>2200:
        legenda=legenda[:legenda.rfind("\nFontes e horários completos:")]+ "\nFontes: https://idap.mdr.gov.br/ e https://avisos.inmet.gov.br/\n@previsaorj"
    if len(legenda)>2200: raise ValueError("Legenda excede limite; manter detalhes completos no manifesto")
    texto=normal(json.dumps([bia,bira,legenda],ensure_ascii=False))
    for nome in SULFLU:
        if re.search(r"(?<!\w)"+re.escape(nome)+r"(?!\w)",texto):
            raise ValueError("Localidade SulFlu no roteiro: "+nome)
    return bia,bira,legenda,nivel,fonte

def blocos_apresentacao(bia,bira):
    """Blocos na ordem de fala; o último sempre termina com a fala final da rede."""
    from fala_final import com_fala_final
    blocos=_blocos_apresentacao(bia,bira)
    if blocos:
        personagem,beats=blocos[-1]
        ultima=dict(beats[-1])
        ultima["fala"]=com_fala_final(ultima["fala"]); ultima["legenda"]=com_fala_final(ultima["legenda"])
        blocos[-1]=(personagem,beats[:-1]+[ultima])
    return blocos

def _blocos_apresentacao(bia,bira):
    pares=[(personagem,b) for personagem,beats in (("bia",bia),("bira",bira)) for b in beats]
    if pares and all("ordem_alerta" in b for _,b in pares):
        pares.sort(key=lambda p:p[1]["ordem_alerta"])
    blocos=[]
    for personagem,b in pares:
        if not blocos or blocos[-1][0]!=personagem: blocos.append((personagem,[]))
        blocos[-1][1].append(b)
    return blocos

def extras_oficiais(avisos):
    """Apenas faixas literalmente expressas em todos os avisos do grupo."""
    import html
    padrao=r"(?i)(?:(?:até|entre|de)\s+)?\d+(?:[,.]\d+)?(?:\s*(?:a|e|[-–])\s*\d+(?:[,.]\d+)?)?\s*(?:mm(?:\s*/\s*(?:h|dia)|\s+em\s+\d+\s*(?:h|horas?))?|km\s*/\s*h)\b"
    conjuntos=[]
    for aviso in avisos:
        txt=html.unescape(re.sub(r"<[^>]+>"," ",aviso.get("descricao","")))
        conjuntos.append({" ".join(m.group(0).split()) for m in re.finditer(padrao,txt)})
    comuns=set.intersection(*conjuntos) if conjuntos else set()
    linhas=[]
    for unidade,rotulo in (("mm","CHUVA"),("km","VENTOS")):
        valores=sorted(v for v in comuns if unidade in v.lower())
        if valores:
            texto=" · ".join(valores)
            if len(texto)<=100: linhas.append((rotulo,texto))
    return linhas

def legenda_painel(e):
    """Agrupa municípios com os mesmos riscos, sem repetir nomes nem truncar."""
    from plantao_rj.coletar import normal, filtrar_cidades
    grupos={}
    for a in e["avisos"]:
        grupos.setdefault((normal(a["evento"]),a["severidade"]),[]).append(a)
    ordem={"Extreme":3,"Severe":2,"Moderate":1,"Minor":0}
    grupos=sorted(grupos.items(),key=lambda kv:-ordem.get(kv[0][1],0))
    codigos={n:[] for n in e["cidades"]}
    chaves=[]
    detalhe=[]
    for i,((_,sev),avisos) in enumerate(grupos,1):
        evento=avisos[0]["evento"]
        grau=NIVEIS[sev].split(" · ")[0].lower()
        nomes=sorted(filtrar_cidades([n for a in avisos for n in a["cidades"]]),key=normal)
        fontes=" e ".join(sorted({a["fonte"] for a in avisos}))
        fim=min(a["fim"] for a in avisos); ultimo=max(a["fim"] for a in avisos)
        validade=horario(fim) if horario(fim)==horario(ultimo) else horario(fim)+" a "+horario(ultimo)
        chaves.append(f"{i} — {evento} ({grau}) · {fontes} · até {validade}")
        detalhe.append(chaves[-1]+"\n"+", ".join(nomes))
        for n in nomes: codigos[n].append(str(i))
    por_comb={}
    for nome,cods in codigos.items(): por_comb.setdefault(tuple(cods),[]).append(nome)
    linhas=[f"[{', '.join(cods)}] "+", ".join(sorted(nomes,key=normal)) for cods,nomes in por_comb.items()]
    cab="🚨 ALERTA METEOROLÓGICO — RJ\nConfira sua cidade e os números dos avisos associados.\n"
    rod="\nDefesa Civil 199 | Bombeiros 193.\nFontes: IDAP / INMET.\n@previsaorj"
    direta="🚨 ALERTA METEOROLÓGICO — RJ\n"+"\n\n".join(detalhe)+rod
    compacta=cab+"\n".join(chaves)+"\n\nMUNICÍPIOS POR AVISO:\n"+"\n".join(linhas)+rod
    if len(direta)<=2200: return direta,[],"\n\n".join(detalhe)
    if len(compacta)<=2200: return compacta,[],"\n\n".join(detalhe)
    # A união nominal cabe usualmente no RJ; a associação detalhada fica em
    # comentários de prévia. Não automatizar comentários nesta edição.
    base="🚨 ALERTA METEOROLÓGICO — RJ\nMunicípios com aviso:\n"+", ".join(sorted(codigos,key=normal))
    base+="\n\nConfira os avisos por risco nos comentários complementares."+rod
    if len(base)>2200: raise ValueError("Lista nominal excede limite da legenda")
    comentarios=[]
    for bloco in detalhe:
        cabecalho,nomes=bloco.split("\n",1)
        parte=cabecalho+"\n"
        for nome in nomes.split(", "):
            sep="" if parte.endswith("\n") else ", "
            if len(parte)+len(sep)+len(nome)>1900:
                comentarios.append(parte)
                parte=cabecalho+" (continuação)\n"
                sep=""
            parte+=sep+nome
        comentarios.append(parte)
    return base,comentarios,"\n\n".join(detalhe)

def roteiro_painel(rel,e):
    from plantao_rj.coletar import normal
    bia,bira,_,nivel,fonte=roteiro_consolidado(rel,e)
    legenda,comentarios,lista=legenda_painel(e)
    for b in bia+bira:
        d=b["dados"]
        grupo=[a for a in e["avisos"] if normal(a["evento"])==normal(d["titulo"]) and NIVEIS[a["severidade"]].split(" · ")[0]==d.get("grau_alerta")]
        if grupo:
            datas=sorted({datetime.fromisoformat(a["fim"]).astimezone(TZ).date() for a in grupo})
            validade=validade_fala(grupo)
            d.update(fonte_painel=" e ".join(sorted({a["fonte"] for a in grupo})),
                     validade_painel=validade,extras_painel=extras_oficiais(grupo))
    ultimo=max(bia+bira,key=lambda b:b["ordem_alerta"])
    chamada="Confira na descrição do vídeo se sua cidade está na lista."
    if comentarios: chamada="Confira sua cidade na descrição e os avisos nos comentários."
    ultimo["fala"]=ultimo["fala"].replace("Digite aqui o nome da sua cidade ou do seu bairro que eu te falo a previsão.",chamada+" Digite aqui o nome da sua cidade ou do seu bairro que eu te falo a previsão.")
    ultimo["legenda"]=ultimo["fala"]
    ultimo["fala"] += " Siga nosso perfil e envie para alguém da região."
    ultimo["legenda"]=ultimo["fala"]
    ultimo["dados"]["detalhe"]="O QUE FAZER: "+ultimo["fala"].split("Emergência:")[0].split("Fonte:")[-1].strip()
    # Orientações e convite na legenda sem exceder o limite do Instagram.
    orient="\nO que fazer: "+("Não atravesse áreas alagadas. " if any(a["tipo"] in {"chuva","inundacao","alagamento","enxurrada","temporal"} for a in e["avisos"]) else "")+("Procure abrigo seguro. " if any(a["tipo"] in {"vento","granizo","ciclone","tornado","temporal"} for a in e["avisos"]) else "")+("Beba água e evite o sol forte. " if any(a["tipo"]=="calor" for a in e["avisos"]) else "")+"Siga as orientações oficiais. Sua cidade está na lista? Siga @previsaorj e envie para alguém da região."
    if len(legenda+orient)<=2200: legenda+=orient
    else: comentarios.append(orient.strip())
    ultimo["dados"]["extras_painel"]=[("EMERGÊNCIA","Defesa Civil 199 · Bombeiros 193")]
    return bia,bira,legenda,nivel,fonte,comentarios,lista

CSS_PAINEL=""".painel-rj {position:absolute;top:245px;left:55px;right:110px;padding:26px 30px 28px;background:#f8fafc;border:6px solid #14283b;border-radius:26px;box-shadow:0 12px 0 #14283b;color:#14283b;}
.painel-rj .al-carimbo {position:relative;top:auto;left:auto;right:auto;display:flex;justify-content:flex-start;margin-bottom:14px;}
.painel-rj .al-carimbo span {font-size:30px;max-width:730px;padding:7px 16px;border:3px solid #14283b;box-shadow:none;transform-origin:left center;}
.painel-rj .al-titulo {position:relative;top:auto;left:auto;right:auto;text-align:left;max-width:680px;min-height:60px;color:#14283b;text-shadow:none;font-size:61px;line-height:1.05;padding-bottom:12px;}
.painel-rj .al-icone {position:absolute;top:78px;left:auto;right:15px;width:92px;height:92px;}
.painel-rj .al-det {position:relative;top:auto;left:auto;right:auto;display:block;}
.painel-linha {display:flex;align-items:flex-start;gap:14px;padding:10px 0;border-top:2px dashed #b5c3cf;font-size:36px;line-height:1.15;}
.painel-linha b {flex:0 0 160px;font-size:29px;color:#006c72;}
.painel-rj .painel-linha span {flex:1;background:none;border:none;border-radius:0;font-size:36px;color:#14283b;padding:0;text-align:left;max-width:none;line-height:1.12;overflow-wrap:break-word;}
"""

def painel_rj(d,compor):
    """Painel do aviso no visual do RJ; usado no alerta e na abertura do Reel das 18h."""
    esc=compor.esc
    grau=d.get("grau_alerta")
    cor={"VERMELHO":"#bd2828","LARANJA":"#f28c28","AMARELO":"#f5ce39"}.get(grau,"#d63a2f")
    txt="#14283b" if grau in ("AMARELO","LARANJA") else "#ffffff"
    rotulo=" · ".join(x for x in (d.get("estado_aviso") if d.get("estado_aviso")=="AMANHÃ" else "",
                                  grau or "ATENÇÃO",d.get("fonte_painel","UTILIDADE PÚBLICA")) if x)
    linhas=[("ONDE" if grau else "CONFIRA",d["detalhe"])]
    if d.get("validade_painel"): linhas.append(("VALIDADE",d["validade_painel"]))
    linhas+=[tuple(x) for x in d.get("extras_painel") or []]
    rows="".join(f'<div class="painel-linha"><b>{esc(k)}</b><span>{esc(v)}</span></div>' for k,v in linhas)
    tema=compor.tema_visual({"tipo":"alerta","dados":d,"fala":d.get("titulo",""),"legenda":d.get("titulo","")})
    ico=compor.icone_tempo(tema,92) if tema!="tempo" else ""
    return f'''<div class="al-fundo"></div><div class="painel-rj">
            <div class="al-carimbo" data-layout-allow-overlap="true"><span style="background:{cor};color:{txt}">{esc(rotulo)}</span></div>
            <div class="al-titulo">{esc(d["titulo"])}</div>
            <div class="al-icone">{ico}</div>
            <div class="al-det">{rows}</div></div>'''

def main():
    rel = json.loads((OUT/"consulta.json").read_text())
    e = fresh(rel)
    previa=bool(e.get("avisos"))
    if previa:
        bia,bira,legenda,nivel,fonte,comentarios,lista=roteiro_painel(rel,e)
        (OUT/"LISTA_COMPLETA.txt").write_text(lista,encoding="utf-8")
        (OUT/"COMENTARIOS_PREVIA.json").write_text(json.dumps(comentarios,ensure_ascii=False,indent=2),encoding="utf-8")
    else:
        bia, bira, legenda, nivel, fonte = roteiro(rel, e)
    from plantao_rj.cemaden_contexto import complementar_legenda
    legenda = complementar_legenda(legenda, rel)
    (OUT/"LEGENDA.txt").write_text(legenda, encoding="utf-8")
    sys.path.insert(0, str(ROOT/"hyperframes"))
    import gerar_hf as hf
    import compor
    from src.previsao_rj.editorial import formats, duracao
    # Isolado neste processo: os Reels normais continuam usando seu roteiro.
    duracao.cortar_para_janela = lambda beats, durations, *_a, **_k: (beats, [])
    original = compor.compor
    cena_original = compor.FAB["alerta"]
    icone_original = compor.icone_tempo
    def icone_alerta(tema,tamanho=200):
        if tema=="inundacao":
            return f'<svg viewBox="0 0 120 120" width="{tamanho}" height="{tamanho}"><path d="M20 58 L60 18 L100 58 H90 V88 H30 V58 Z" fill="#fff" stroke="#14283b" stroke-width="5"/><path d="M10 83 Q25 70 40 83 T70 83 T100 83 T120 83 M10 102 Q25 89 40 102 T70 102 T100 102 T120 102" fill="none" stroke="#60a5fa" stroke-width="9" stroke-linecap="round"/></svg>'
        return icone_original(tema,tamanho)
    compor.icone_tempo=icone_alerta
    def cena_alerta(p,cena,bat):
        html=cena_original(p,cena,bat)
        grau=bat[cena["batidas"][0]]["dados"].get("grau_alerta")
        cor={"VERMELHO":"#bd2828","LARANJA":"#f28c28","AMARELO":"#f5ce39"}.get(grau,"#d63a2f")
        txt="#14283b" if grau in ("AMARELO","LARANJA") else "#ffffff"
        rotulo=grau or "ATENÇÃO"
        if previa:
            d=bat[cena["batidas"][0]]["dados"]
            return compor._scene(cena,p,compor.RED,painel_rj(d,compor))
        return html.replace('<div class="al-carimbo" data-layout-allow-overlap="true"><span>ATENÇÃO</span>',
            '<div class="al-carimbo" data-layout-allow-overlap="true"><span style="background:'+cor+';color:'+txt+'">'+compor.esc(rotulo)+'</span>')
    compor.FAB["alerta"]=cena_alerta
    original_ticker = compor.ticker
    compor.ticker = lambda p: ('<div class="tk-faixa"><div class="tk-rot">ALERTA</div>'
        '<div class="tk-janela"><div id="tk-trilho">DEFESA CIVIL 199 • BOMBEIROS 193 • '
        + compor.esc(fonte) + ' • @PREVISAORJ</div></div></div>')
    def compor_alerta(p):
        p["ceu"] = "tempestade"
        p["cidades"] = []
        html = original(p).replace(">PREVISÃO</div>", ">ALERTA</div>")
        html = html.replace("</style>", """
.al-titulo {font-size:92px;top:455px;left:65px;right:130px;}
.al-det {top:570px;left:65px;right:130px;}
.al-det span {font-size:43px;max-width:820px;line-height:1.15;padding:12px 24px;overflow-wrap:break-word;}
.al-carimbo {top:780px;right:100px;}
.al-carimbo span {font-size:43px;max-width:850px;text-align:center;}
.bc-faixa {background:#d63a2f;}
</style>""")
        if previa:
            html=html.replace("</style>","\n"+CSS_PAINEL+"</style>")
        return html
    compor.compor = compor_alerta
    os.environ["PREVISAO_RJ_HORA_ALVO"] = str(datetime.now(TZ).hour)
    bloco = {"date":rel["data"],"locations":[]}
    snap = {"forecast":{"today":bloco,"tomorrow":bloco}, "alerta_14h": True}   # partes: só a última leva a fala final
    partes = []
    for idx,(personagem, beats) in enumerate(blocos_apresentacao(bia,bira)):
        formats.prepare = lambda *args, **kwargs: {"beats":beats}
        p = OUT/f"parte_{idx:02d}_{personagem}.mp4"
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

# --- Política de alertas (10/12/2026): roteiro curto de 3 falas -----------------
# Nível e significado; quando começa/termina e o que esperar; uma orientação.
# Legenda, recorte (sem Sul Fluminense) e painéis continuam os de cima.
_roteiro_consolidado_original = roteiro_consolidado


def roteiro_consolidado(rel, e):
    bia, bira, legenda, nivel, fonte = _roteiro_consolidado_original(rel, e)
    try:
        from politica_alertas import refazer_falas
        from plantao_rj.coletar import filtrar_cidades
        ordem = sorted(bia + bira, key=lambda b: b.get("ordem_alerta", 0))
        cidades = []
        for b in ordem:
            if b["dados"].get("titulo") != "ORIENTAÇÕES":
                cidades += [c.strip() for c in str(b["dados"].get("detalhe", "")).split(" · ") if c.strip()]
        d0 = ordem[0]["dados"]
        orig = [{"dados": {"fonte_painel": fonte, "detalhe": ", ".join(cidades), "titulo": d0.get("titulo"),
                           "grau_alerta": d0.get("grau_alerta", ""), "tema": d0.get("tema", "")}}]
        avisos = [dict(a, cidades=filtrar_cidades(a.get("cidades") or [])) for a in e.get("avisos", [])]
        novos = refazer_falas(orig, avisos, datetime.now(TZ), TZ)
        if len(novos) == 3:
            bia, bira = [], []
            for i, b in enumerate(novos):
                d = b["dados"]
                dd = {"titulo": d.get("titulo"), "detalhe": d.get("detalhe"),
                      "grau_alerta": d.get("grau_alerta", ""), "tema": d.get("tema", "")}
                (bia if b["quem"] == "bia" else bira).append(
                    {"tipo": "alerta", "fala": b["fala"], "legenda": b["fala"], "ordem_alerta": i, "dados": dd})
    except Exception as exc:  # pragma: no cover
        print("[politica_alertas] falas antigas:", repr(exc))
    return bia, bira, legenda, nivel, fonte



# --- Alerta completo (27/12/2026): vento, chuva, granizo, validade, pico e cidades ---
_roteiro_painel_original = roteiro_painel


def roteiro_painel(rel, e):
    from alerta_completo import refazer, sem_emoji
    from plantao_rj.coletar import SULFLU, filtrar_cidades, normal
    bia, bira, legenda, nivel, fonte, comentarios, lista = _roteiro_painel_original(rel, e)
    legenda = sem_emoji(legenda)
    try:
        avisos = [dict(a, cidades=filtrar_cidades(a["cidades"])) for a in e["avisos"]]
        novos, completa = refazer([], legenda, avisos, "Rio de Janeiro", "@previsaorj", datetime.now(TZ), TZ)
        texto = normal(json.dumps([novos, completa], ensure_ascii=False))
        if novos and not any(re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", texto) for n in SULFLU):
            novos = [dict(b, ordem_alerta=i) for i, b in enumerate(novos)]
            return ([b for b in novos if b["quem"] == "bia"], [b for b in novos if b["quem"] == "bira"],
                    completa, nivel, fonte, [], lista)
    except Exception as exc:  # pragma: no cover
        print("[alerta_completo] texto anterior mantido:", repr(exc))
    return bia, bira, legenda, nivel, fonte, comentarios, lista


if __name__ == "__main__":
    main()

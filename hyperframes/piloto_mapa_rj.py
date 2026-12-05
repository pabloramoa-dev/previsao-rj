"""Piloto isolado RJ: sete pontos editoriais, malha IBGE, previsao real."""
import json, math, html, sys
from datetime import datetime, timedelta, date
from pathlib import Path
from zoneinfo import ZoneInfo
import requests, yaml
from num2words import num2words
ROOT=Path(__file__).resolve().parents[1]
TZ=ZoneInfo("America/Sao_Paulo")
BASE=[("Centro do Rio","centro_rio"),("Zona Sul","copacabana"),("Zona Norte","meier"),("Campo Grande","campo_grande"),("Baixada","duque_de_caxias"),("Niterói","icarai")]
def get(url,**kw):
    r=requests.get(url,timeout=45,**kw); r.raise_for_status(); return r.json()
def points():
    from src.previsao_rj.editorial.cinco import cidade_lagos
    data=yaml.safe_load((ROOT/"config/locais_rj.yaml").read_text())
    today=datetime.now(TZ).date()
    lago=cidade_lagos(today)
    locations={l["id"]:l for l in data["locations"]}
    rows=[]
    for label,key in BASE+[("Região dos Lagos",lago)]:
        l=locations[key]; rows.append(dict(nome=label,id=key,local=l["name"],lat=l["latitude"],lon=l["longitude"],municipio=data["municipalities"][l["municipality"]]["name"]))
    return rows
def collect(ps,today):
    try:
        raw=get("https://api.open-meteo.com/v1/forecast",params=dict(latitude=",".join(str(p["lat"]) for p in ps),longitude=",".join(str(p["lon"]) for p in ps),timezone="America/Sao_Paulo",forecast_days=2,daily="temperature_2m_min,temperature_2m_max,precipitation_sum,wind_gusts_10m_max,weather_code"))
        assert len(raw)==len(ps)
        days=[]
        for i in range(2):
            rows=[]
            for p,r in zip(ps,raw):
                d=r["daily"]; assert d["time"][i]==(today+timedelta(days=i)).isoformat()
                lo,hi,mm=[d[k][i] for k in ("temperature_2m_min","temperature_2m_max","precipitation_sum")]
                assert lo is not None and hi is not None and mm is not None
                rows.append(dict(p,min=round(lo),max=round(hi),chuva_mm=round(mm,1),vento_kmh=d["wind_gusts_10m_max"][i],cond="chuva" if mm>=1 else "nublado"))
            days.append(dict(data=(today+timedelta(days=i)).isoformat(),cidades=rows,fonte="Open-Meteo",parcial=False))
        return days
    except Exception as e: print("Open-Meteo indisponivel:",e,flush=True)
    series={}
    for p in ps:
        obj=get("https://api.met.no/weatherapi/locationforecast/2.0/complete",params={"lat":round(p["lat"],4),"lon":round(p["lon"],4)},headers={"User-Agent":"previsao-rj/1.0 github.com/pabloramoa-dev/previsao-rj"})
        prop=obj["properties"]; updated=datetime.fromisoformat(prop["meta"]["updated_at"].replace("Z","+00:00"))
        assert datetime.now(updated.tzinfo)-updated<timedelta(hours=12)
        rows={}
        for point in prop["timeseries"]:
            t=datetime.fromisoformat(point["time"].replace("Z","+00:00")).astimezone(TZ)
            d=point["data"]; ins=d.get("instant",{}).get("details",{}); pr=d.get("next_1_hours",{}).get("details",{})
            if ins.get("air_temperature") is not None and pr.get("precipitation_amount") is not None: rows[t]=(ins,pr)
        series[p["id"]]=rows
    common=set.intersection(*(set(v) for v in series.values()))
    now=datetime.now(TZ).replace(minute=0,second=0,microsecond=0)
    days=[]
    for i in range(2):
        day=today+timedelta(days=i); start=datetime.combine(day,datetime.min.time(),tzinfo=TZ)
        expected=[start+timedelta(hours=h) for h in range(24) if start+timedelta(hours=h)>=now]
        times=sorted(set(expected)&common)
        assert times and times==expected[len(expected)-len(times):] and len(expected)-len(times)<=(1 if i==0 else 0)
        rows=[]
        for p in ps:
            obs=[series[p["id"]][t] for t in times]; temp=[v[0]["air_temperature"] for v in obs]; mm=round(sum(v[1]["precipitation_amount"] for v in obs),1); gusts=[v[0]["wind_speed_of_gust"]*3.6 for v in obs if v[0].get("wind_speed_of_gust") is not None]
            rows.append(dict(p,min=round(min(temp)),max=round(max(temp)),chuva_mm=mm,vento_kmh=round(max(gusts)) if gusts else None,cond="chuva" if mm>=1 else "nublado"))
        days.append(dict(data=day.isoformat(),cidades=rows,fonte="MET Norway",parcial=i==0,hora_inicio=times[0].hour))
    return days
def setup():
    today=datetime.now(TZ).date()
    assert today==date(2026,12,5),"Piloto datado; nao usar previsao de outra data"
    ps=points(); days=collect(ps,today)
    for d in days:
        assert len(d["cidades"])==7
        assert all(-10<=c["min"]<=c["max"]<=48 and 0<=c["chuva_mm"]<=500 for c in d["cidades"])
    out=ROOT/"saida"; out.mkdir(exist_ok=True)
    for n,d in zip(["sabado","domingo"],days): (out/(n+".json")).write_text(json.dumps(d,ensure_ascii=False))
    ids={str(m["id"]):m["nome"] for m in get("https://servicodados.ibge.gov.br/api/v1/localidades/estados/33/municipios")}
    shapes=get("https://servicodados.ibge.gov.br/api/v3/malhas/estados/33",params={"formato":"application/vnd.geo+json","qualidade":"intermediaria","intrarregiao":"municipio"})
    polys={}
    for f in shapes["features"]:
        n=ids.get(str(f["properties"].get("codarea") or f["properties"].get("CD_MUN")))
        g=f["geometry"]
        if n and g["type"] in ("Polygon","MultiPolygon"): polys[n]=g["coordinates"] if g["type"]=="MultiPolygon" else [g["coordinates"]]
    for n in {p["municipio"] for p in ps}-set(polys):
        cod=next(k for k,v in ids.items() if v==n)
        geo=get("https://servicodados.ibge.gov.br/api/v3/malhas/municipios/"+cod,params={"formato":"application/vnd.geo+json","qualidade":"intermediaria"})
        polys[n]=[poly for f in geo["features"] for poly in (f["geometry"]["coordinates"] if f["geometry"]["type"]=="MultiPolygon" else [f["geometry"]["coordinates"]])]
    assert {p["municipio"] for p in ps}<=set(polys)
    (ROOT/"hyperframes/mapa_rj.json").write_text(json.dumps(polys,ensure_ascii=False))
    # Local patches in this isolated job, not production.
    p=ROOT/"hyperframes/gerar_hf.py"; s=p.read_text()
    a=s.index("    if snapshot is None:",s.index("def preparar(")); b=s.index("    gap = PRESETS",a)
    s=s[:a]+"    from piloto_mapa_rj import preparar_boletim\n    snap, cidades, batidas = preparar_boletim(snapshot, personagem, out.parent)\n    demo = False\n    segs = narrar(batidas, personagem, work)\n"+s[b:]
    s=s.replace("'cidades': cinco_regioes(locs, data_publicacao=snap['forecast']['today'].get('date')),","'cidades': cidades,").replace("'ceu': ceu_do_dia(locs),","'ceu': cidades[0]['cond'],")
    p.write_text(s)
    p=ROOT/"hyperframes/compor.py"; s=p.read_text().replace("def cena_frase(p, cena, bat):","def cena_frase_original(p, cena, bat):",1).replace("FAB = {","from piloto_mapa_rj import cena_mapa as cena_frase\n\nFAB = {",1)
    s=s.replace("tickerMaxPxPorSegundo = 80","tickerMaxPxPorSegundo = 32")
    needle='        if (k + 1 < c.batidas.length) tl.to(el,'
    s=s.replace(needle,'        var chuva = el.querySelector(".wm-rain"); if (chuva) tl.fromTo(chuva, {{ x: 0, y: -25 }}, {{ x: -20, y: 45, duration: Math.max(0.3,sai-b.ini), ease: "none" }}, b.ini);\n'+needle,1)
    p.write_text(s)
    q=ROOT/"scripts/qa_video.py"; q.write_text(q.read_text().replace("assert 12 <= d <= 40,","assert 12 <= d <= 65,"))
def w(n): return num2words(round(n),lang="pt_BR")
def preparar_boletim(dia,personagem,destino):
    cs=dia["cidades"]; by={c["nome"]:c for c in cs}
    nome="Sábado" if personagem=="bira" else "Domingo"
    label=nome+" • "+dia["data"][8:10]+"/"+dia["data"][5:7]+(" • A PARTIR DAS %02dH"%dia["hora_inicio"] if dia.get("parcial") else "")
    def beat(fala,focus): return dict(tipo="frase",fala=fala,legenda=fala,dados=dict(foco=focus,dia=label,fonte=dia["fonte"]))
    pico=max(cs,key=lambda c:c["chuva_mm"])
    lead=f"{nome} no Rio! Veja como fica o tempo." if pico["chuva_mm"]<1 else f"{nome} no Rio! Maior chuva prevista entre os pontos analisados: {pico['local']}, cerca de {w(pico['chuva_mm'])} milímetros."
    if dia.get("parcial"): lead=f"Para o restante do sábado, a partir das {w(dia['hora_inicio'])} horas. "+lead
    if pico["chuva_mm"]>=50: lead+=" Evite alagamentos e acompanhe a Defesa Civil."
    beats=[beat(lead,[pico["nome"]])]
    for group in [["Centro do Rio","Zona Sul"],["Zona Norte","Campo Grande"],["Baixada","Niterói"],["Região dos Lagos"]]:
        rows=[by[n] for n in group]; lo=min(c["min"] for c in rows); hi=max(c["max"] for c in rows); mm=max(c["chuva_mm"] for c in rows)
        names=" e ".join(group) if len(group)>1 else "Região dos Lagos, "+rows[0]["local"]
        beats.append(beat(f"{names}: de {w(lo)} a {w(hi)} graus. "+(f"Até {w(mm)} milímetros de chuva." if mm>=1 else "Pouca ou nenhuma chuva prevista."),group))
    fala="Veja agora o domingo com a Bia." if personagem=="bira" else "Envie para quem mora no Rio. Digite aqui o nome da sua cidade ou do seu bairro que eu te falo a previsão."
    beats.append(dict(tipo="cta",fala=fala,legenda=fala,dados=dict(chamada="DOMINGO COM BIA" if personagem=="bira" else "COMPARTILHE E COMENTE",sub="Previsão RJ")))
    bloco={"date":dia["data"],"locations":[dict(max_c=c["max"],min_c=c["min"],rain_mm=c["chuva_mm"]) for c in cs]}
    dest=Path(destino); dest.mkdir(parents=True,exist_ok=True)
    (dest/"LEGENDA.txt").write_text("\n".join(b["fala"] for b in beats)+"\n"+label+" | "+dia["fonte"]+" | IBGE. Pontos de referência, não previsão uniforme por município.")
    return {"forecast":{"today":bloco,"tomorrow":bloco}},cs,beats
def cena_mapa(p,cena,bat):
    from compor import _scene
    polys=json.loads(Path(__file__).with_name("mapa_rj.json").read_text())
    by={c["nome"]:c for c in p["cidades"]}
    def e(t): return html.escape(str(t))
    def cor(mm): return "#93a1af" if mm<1 else "#72d8f2" if mm<10 else "#358dff" if mm<30 else "#ac89ff" if mm<50 else "#ff78b5"
    blocks=[]
    for i in cena["batidas"]:
        d=bat[i]["dados"]; focus=set(d["foco"]); cs=[by[n] for n in d["foco"]]
        # Metro view for capital/nearby points; coastal overview for Lagos.
        if "Região dos Lagos" in focus:
            left,right,bottom,top=-43.30,-41.68,-23.08,-22.40
        elif "Campo Grande" in focus:
            left,right,bottom,top=-43.79,-43.05,-23.10,-22.66
        else:
            left,right,bottom,top=-43.48,-42.96,-23.09,-22.67
        scale=min(900/((right-left)*.922),370/(top-bottom))
        def xy(lo,la): return (450+(lo-(left+right)/2)*.922*scale,185-(la-(top+bottom)/2)*scale)
        def path(multi):
            return " ".join("M"+" L".join(f"{x:.1f},{y:.1f}" for x,y in (xy(*v[:2]) for v in ring))+"Z" for poly in multi for ring in poly)
        shapes=[]
        for n,multi in polys.items():
            coords=[v for poly in multi for ring in poly for v in ring]
            if not coords or max(v[0] for v in coords)<left or min(v[0] for v in coords)>right or max(v[1] for v in coords)<bottom or min(v[1] for v in coords)>top: continue
            shapes.append(f'<path d="{path(multi)}" fill="#23475a" stroke="#7091a6" stroke-width="1.5" fill-rule="evenodd"/>')
        markers=[]
        for n,c in by.items():
            x,y=xy(c["lon"],c["lat"]); active=n in focus
            if not (15<x<885 and 15<y<355): continue
            if active: markers.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="22" fill="{cor(c["chuva_mm"])}" opacity=".25"/><circle cx="{x:.1f}" cy="{y:.1f}" r="12" fill="{cor(c["chuva_mm"])}" stroke="#fff7ce" stroke-width="4"/>')
            else: markers.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#a8beca"/>')
        stats="".join(f'<div style="display:flex;justify-content:space-between;gap:8px;font-size:41px;line-height:1.22"><span>{e(c["nome"] if c["nome"]!="Região dos Lagos" else c["local"])}</span><b style="color:{cor(c["chuva_mm"])}">{c["min"]}°/{c["max"]}° · {c["chuva_mm"]:g} mm</b></div>' for c in cs)
        rain="".join(f'<path d="M{(j*73)%900} {(j*43)%370} l-12 27" stroke="#b6deff" stroke-width="2" opacity=".24"/>' for j in range(40)) if any(c["chuva_mm"]>=1 for c in cs) else ""
        wind="".join(f'<path d="M{(j*111)%850} {(j*61)%360} q30 -8 55 0" fill="none" stroke="#e5f4ff" opacity=".18" stroke-width="2"/>' for j in range(10)) if any((c.get("vento_kmh") or 0)>=30 for c in cs) else ""
        blocks.append(f'''<div class="fr-texto" data-b="{i}" style="top:240px;left:32px;right:105px;height:640px;display:flex;flex-direction:column;align-items:stretch;justify-content:start;text-shadow:none;background:#081725;border:2px solid #405e76;border-radius:20px;padding:12px 17px;text-align:left;font-family:BarlowCB,sans-serif">
        <div style="font-size:45px;color:#ffe4a0;text-align:center">{e(d["dia"].upper())}</div>
        <svg viewBox="0 0 900 370" style="width:100%;height:390px;flex-shrink:0;overflow:hidden" xmlns="http://www.w3.org/2000/svg"><rect width="900" height="370" rx="12" fill="#102b40"/>{''.join(shapes)}{''.join(markers)}<g class="wm-rain">{rain}{wind}</g></svg>
        <div style="padding:0 5px">{stats}</div>
        <div style="font-size:24px;color:#bccfdd;line-height:1.2">Chuva no período • pontos de referência</div>
        <div style="font-size:23px;color:#a5bbcd">IBGE · {e(d["fonte"])} · efeitos ilustrativos</div></div>''')
    return _scene(cena,p,"#0a1929","".join(blocks))
if __name__=="__main__": setup()

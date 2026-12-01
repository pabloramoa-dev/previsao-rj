"""Consulta semanal oficial e render do boletim de trânsito. Falha fechada."""
import asyncio, datetime as dt, hashlib, json, os, re, sys, unicodedata
from pathlib import Path
from urllib.parse import urljoin,urlparse,parse_qs,unquote
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup
from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
BASE="https://rodovias.motiva.com.br"
LIST=BASE+"/riosp/noticias/"
TZ=ZoneInfo("America/Sao_Paulo")
NOW=dt.datetime.now(TZ)
TODAY=NOW.date()
OUT=Path(os.environ.get("OUT_DIR","output/serra_araras")).resolve()
OUT.mkdir(parents=True,exist_ok=True)
CHANNEL=os.environ.get("EXPECTED_IG_USERNAME","previsaorj")
def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD",s.casefold()) if not unicodedata.combining(c))
def official(u):
    p=urlparse(u)
    return p.scheme=="https" and p.netloc=="rodovias.motiva.com.br" and re.match(r"/riosp/noticias/20\d\d/",p.path)
SEEDS=[
    BASE+"/riosp/noticias/2026/novembro/desmontes-de-rochas-na-serra-das-araras-acontecem-nos-dias-1---3/",
    BASE+"/riosp/noticias/2026/novembro/serra-das-araras-atinge-marco-de-91--das-obras-com-lancamento-de/",
]
async def crawl_page(crawler,url):
    try:
        result=await crawler.arun(url,config=CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, check_robots_txt=True,
            wait_until="domcontentloaded", page_timeout=30000,
            delay_before_return_html=2.0))
        if not result.success:
            print("Crawl4AI indisponível",url,str(result.error_message)[:300]); return None
        final=getattr(result,"redirected_url",None) or result.url
        if official(url) and not official(final):
            print("Redirecionamento não oficial",url); return None
        soup=BeautifulSoup(result.html or "", "html.parser")
        print("Crawl4AI OK",url,"HTML",len(result.html or ""))
        return soup
    except Exception as e:
        print("Crawl4AI erro",url,type(e).__name__); return None
def official_links(soup,url):
    if soup is None: return set()
    links=set()
    for a in soup.select("a[href]"):
        href=urljoin(url,a["href"])
        if a["href"].startswith("/url?"):
            href=parse_qs(urlparse(a["href"]).query).get("q",[""])[0]
        href=href.split("?")[0]
        if official(href) and ("serra-das-araras" in href or "serra-araras" in href):
            links.add(href.rstrip("/")+"/")
    return links
async def crawl_documents():
    links=set(SEEDS)
    browser=BrowserConfig(browser_type="chromium",headless=True,verbose=False)
    async with AsyncWebCrawler(config=browser) as crawler:
        for url in [LIST,BASE+"/riosp/busca-de-noticias/",BASE+"/riosp/"]:
            links.update(official_links(await crawl_page(crawler,url),url))
        queries=["Serra das Araras interdições", "Serra das Araras desmontes rochas", "Serra das Araras lançamento vigas"]
        for term in queries:
            query="site:rodovias.motiva.com.br/riosp/noticias/ "+term+" "+str(TODAY.year)
            try:
                r=requests.get("https://www.bing.com/search",params={"q":query,"format":"rss"},timeout=15)
                r.raise_for_status()
                for item in BeautifulSoup(r.text,"xml").select("item > link"):
                    href=item.get_text(strip=True).split("?")[0]
                    if official(href): links.add(href.rstrip("/")+"/")
            except Exception as e: print("RSS descoberta",type(e).__name__)
        # Priorizar artigos da data corrente e mês anterior, sem limitar por ordem alfabética.
        months=("janeiro","fevereiro","marco","abril","maio","junho","julho","agosto","setembro","outubro","novembro","dezembro")
        recent_months={(str(d.year),months[d.month-1]) for d in (TODAY,TODAY-dt.timedelta(days=10))}
        links={u for u in links if tuple(urlparse(u).path.split("/")[3:5]) in recent_months or u in SEEDS}
        ordered=list(dict.fromkeys(SEEDS+sorted(links,reverse=True)))[:35]
        sem=asyncio.Semaphore(4)
        async def bounded(u):
            async with sem: return u,await crawl_page(crawler,u)
        docs=await asyncio.gather(*(bounded(u) for u in ordered))
    return docs
def collect():
    found=[]; unresolved=[]; evidence=[]
    for u,soup in asyncio.run(crawl_documents()):
        try:
            if soup is None: continue
            if u in SEEDS:
                (OUT/("diagnostico-"+str(SEEDS.index(u))+".txt")).write_text(soup.get_text(" ",strip=True),encoding="utf-8")
            headings=[h.get_text(" ",strip=True) for h in soup.select("h1,h2,h3")]
            og=soup.find("meta",attrs={"property":"og:title"})
            if og and og.get("content"): headings.insert(0,og["content"])
            title=next((h for h in headings if "serra das araras" in norm(h)), "")
            if not title:
                print("Ignorado sem título",u); continue
            t=soup.get_text(" ",strip=True); n=norm(t); nt=norm(title)
            # Restringir análise ao conteúdo editorial, sem rodapé e notícias relacionadas.
            if "escrito por" in n: n=n.split("escrito por",1)[1]
            n=re.split(r"noticias relacionadas|atendimento ao cliente|utilizamos cookies",n,maxsplit=1)[0]
            m=re.search(r"escrito\s*por.{0,240}?\bem\s*[:,]?\s*(\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{4})",re.sub(r"\s+"," ",t),re.I)
            if not m:
                meta=soup.find("meta",attrs={"property":"article:published_time"})
                if meta and meta.get("content"):
                    pub=dt.date.fromisoformat(meta["content"][:10])
                else:
                    # CMS pode separar autor, rótulo e data em blocos.
                    matches=re.findall(r'"(?:datePublished|publicationDate|publishedDate|publishDate)"\s*:\s*"(\d{4}-\d{2}-\d{2})',str(soup),re.I)
                    if not matches:
                        match=re.search(r"(?:assessoria de comunicacao|publicad[oa]|escrito por).{0,300}?(\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{4})",norm(re.sub(r"\s+"," ",t)))
                        if match: pub=dt.datetime.strptime(re.sub(r"\s+","",match[1]),"%d/%m/%Y").date()
                        else:
                            print("Ignorado sem data editorial",u,"trecho",t[t.lower().find("escrito"):t.lower().find("escrito")+350] if "escrito" in t.lower() else "autor não localizado")
                            continue
                    else: pub=dt.date.fromisoformat(matches[0])
            else: pub=dt.datetime.strptime(re.sub(r"\s+","",m[1]),"%d/%m/%Y").date()
            if not TODAY-dt.timedelta(days=10)<=pub<=TODAY: continue
            if not re.search(r"interdi|desmont|detona|bloque|fechamento|vigas|manutenc",nt): continue
            if not re.search(r"interdi|fechamento|bloque",n): continue
            print("Comunicado recente",pub,title)
            evidence.append({"url":u,"title":title,"date":str(pub)})
            default_sp=bool(re.search(r"desmont|detona",nt) and "pista sul (sentido sao paulo)" in n and re.search(r"sentido rio de janeiro.{0,70}(normalmente|normal)",n))
            if re.search(r"\b(cancelad\w*|suspens\w*|sem interdi\w*)\b",n):
                unresolved.append(u); continue
            # Identificar local específico sem misturar obras simultâneas.
            km_match=re.search(r"\bkm\s*(\d{2,3})(?:\s*\+\s*(\d{3}))?",n)
            km=("km "+km_match[1]+("+"+km_match[2] if km_match[2] else "")) if km_match else ""
            rows=[]; explicit=0
            for element in soup.select("li,tr,p"):
                q=norm(element.get_text(" ",strip=True))
                if len(q)>400: continue
                dates=re.findall(r"(?<!\d)(\d{1,2})/(\d{1,2})(?:/(\d{4}))?(?!\d)",q)
                hours=re.findall(r"(?<!\d)(\d{1,2})(?:h(?::?(\d{2}))?|:(\d{2}))\s*(?:as|a|[-–])\s*(\d{1,2})(?:h(?::?(\d{2}))?|:(\d{2}))(?!\d)",q)
                if len(dates)!=1 or len(hours)!=1: continue
                if re.search(r"ambos os sentidos|dois sentidos|nos dois sentidos|pistas sul e norte|pistas norte e sul",q): sentido="Ambos os sentidos"
                elif re.search(r"sentido (sao paulo|sp)\b|pistas? sul",q): sentido="São Paulo"
                elif re.search(r"sentido (rio de janeiro|rio|rj)\b|pistas? norte",q): sentido="Rio de Janeiro"
                elif default_sp: sentido="São Paulo"
                else: continue
                d,mo,y=dates[0]; a,am,ac,b,bm,bc=hours[0]
                if any(int(v or 0) for v in (am,ac,bm,bc)):
                    unresolved.append(u); continue
                a,b=int(a),int(b)
                year=int(y) if y else pub.year+(int(mo)<pub.month and pub.month==12)
                day=dt.date(year,int(mo),int(d))
                if not 0<=a<b<=23: raise ValueError("Horário inválido")
                explicit+=1
                if TODAY<=day<=TODAY+dt.timedelta(days=6) and dt.datetime.combine(day,dt.time(a),TZ)>NOW:
                    rows.append((str(day),a,b,sentido,km))
            print("Linhas futuras extraídas",u,rows,"datas explícitas",explicit)
            if rows: found.append((pub,u,sorted(set(rows))))
            elif not explicit: unresolved.append(u)
        except Exception as e:
            print("Falha de leitura",u,type(e).__name__)
            # Não bloquear por links antigos/inacessíveis de descoberta; se
            # artigo já foi confirmado recente, a falha exige revisão.
            if any(x["url"]==u for x in evidence): unresolved.append(u)
    if unresolved: raise RuntimeError("Comunicado recente não interpretável; revisão necessária: "+str(unresolved))
    if not found: raise RuntimeError("Crawl4AI: sem cronograma oficial vigente e verificável")
    # Combinar comunicados de locais distintos. Para um mesmo local/data,
    # prevalece a publicação mais recente; divergência no mesmo dia bloqueia.
    selected={}
    for pub,url,rows in sorted(found,reverse=True):
        for row in rows:
            key=(row[0],row[4])
            if key not in selected: selected[key]=(pub,url,[row])
            elif selected[key][0]==pub:
                if selected[key][1]!=url and row not in selected[key][2]:
                    raise RuntimeError("Comunicados divergentes no mesmo local/data")
                if row not in selected[key][2]: selected[key][2].append(row)
    rows=sorted({row for _,_,items in selected.values() for row in items})
    sources=sorted({url for _,url,_ in selected.values()})
    report={"rows":rows,"source":sources[0],"sources":sources,"published":str(max(x[0] for x in found)),"checked":NOW.isoformat(),"evidence":evidence}
    (OUT/"consulta.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    return report
def capa_transito(report):
    """Capa independente, com texto na área central segura da grade."""
    from PIL import Image, ImageDraw, ImageFont
    im=Image.new("RGB",(1080,1920),"#10202D")
    draw=ImageDraw.Draw(im)
    def center(s,y,size,color,bold=True):
        name="DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        f=ImageFont.truetype(name,size)
        while draw.textlength(s,font=f)>900 and size>20:
            size-=2; f=ImageFont.truetype(name,size)
        draw.text((540,y),s,font=f,fill=color,anchor="mt")
    for y in (0,1740):
        draw.rectangle((0,y,1080,y+180),fill="#F7C744")
        for x in range(-180,1260,180):
            draw.polygon([(x,y),(x+70,y),(x-110,y+180),(x-180,y+180)],fill="#24313A")
    draw.rounded_rectangle((60,410,1020,1510),radius=48,fill="#142C3C",outline="#426477",width=4)
    draw.rounded_rectangle((196,472,884,566),radius=24,fill="#F7C744")
    center("BOLETIM DE TRÂNSITO",492,43,"#14232D")
    center("SERRA DAS",628,108,"#FFFFFF")
    center("ARARAS",748,144,"#FFFFFF")
    center("VIA DUTRA  •  BR-116",935,49,"#F7C744")
    draw.line((155,1020,925,1020),fill="#426477",width=3)
    center("INTERDIÇÕES",1060,76,"#FFFFFF")
    center("DA SEMANA",1148,76,"#FFFFFF")
    days=sorted(dt.date.fromisoformat(row[0]) for row in report["rows"])
    period=days[0].strftime("%d/%m")
    if days[-1]!=days[0]:
        period+=" A "+days[-1].strftime("%d/%m")
    center(period,1265,57,"#F7C744")
    center("@"+CHANNEL.upper(),1400,35,"#D6E5EC")
    center("FONTE: RIOSP / MOTIVA",1580,32,"#D6E5EC",False)
    path=OUT/"CAPA.jpg"
    im.save(path,"JPEG",quality=95,subsampling=0,optimize=True)
    if path.stat().st_size<10000:
        raise RuntimeError("Capa de trânsito inválida")
    print("Capa de grade exclusiva: Serra das Araras")

def render(report):
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import gerar_hf as hf
    import compor as c
    def beat(fala,tipo="nenhum",**dados):return dict(fala=fala,legenda=fala,tipo=tipo,dados=dados)
    beats=[beat("Vai pegar a Dutra? Confira as interdições na Serra das Araras.")]
    for iso,a,b,sentido,km in report["rows"]:
        d=dt.date.fromisoformat(iso); data=d.strftime("%d/%m")
        beats.append(beat(f"Dia {d.day} do mês {d.month}, das {a} às {b} horas, {sentido}, {km}.","alerta",titulo=data+" · "+hf.DIAS[d.weekday()],detalhe=f"{a}h–{b}h | {sentido.upper()} | {km.upper()}"))
    beats.append(beat("Consulte a RioSP antes de viajar. Envie para quem vai dirigir na Via Dutra nessa semana!","cta",chamada="ENVIE PARA QUEM VAI DIRIGIR NA VIA DUTRA NESSA SEMANA",sub="Fonte: RioSP/Motiva · "+report["published"]))
    hf.demo_batidas=lambda p:({"forecast":{"today":{"date":str(TODAY),"locations":[]}}},"transito_serra_araras",beats)
    c.TITULOS["transito_serra_araras"]="DUTRA: SERRA DAS ARARAS"
    c.APRESENTADOR["bira"]["cargo"]="BOLETIM DE TRÂNSITO"
    c.APRESENTADOR["bira"]["kicker"]="SERVIÇO"
    def ticker(p):
        itens="SERRA DAS ARARAS · BR-116 · FONTE RIOSP/MOTIVA · @"+CHANNEL.upper()
        return '<div class="tk-faixa"><div class="tk-rot">DUTRA</div><div class="tk-janela"><div id="tk-trilho">'+itens+' &#9679; '+itens+'</div></div></div>'
    c.ticker=ticker
    original=c.compor
    brand="PREVISÃO SUL FLUMINENSE" if CHANNEL=="previsaosulflu" else "PREVISÃO RJ"
    c.compor=lambda p:original(p).replace("PREVISÃO DAS 8H","BOLETIM DE TRÂNSITO").replace("PREVISÃO DAS 6H","BOLETIM DE TRÂNSITO").replace("PREVISÃO RJ",brand).replace("@previsaorj","@"+CHANNEL).replace("@PREVISAORJ","@"+CHANNEL.upper())
    if CHANNEL=="previsaosulflu":
        f=Path(hf.AQUI)/"compositions/instagram-follow.html"
        f.write_text(f.read_text().replace("previsaorj",CHANNEL).replace("PREVISAORJ",CHANNEL.upper()).replace("Previsão RJ","Previsão Sul Fluminense"))
    out=OUT/"REEL.mp4"
    p,b,s,w=hf.preparar("bira",out)
    hf.renderizar(out,p);hf.entregar("bira",out,p,b,s,w)
    capa_transito(report)
    caption="Interdições programadas na Serra das Araras – Via Dutra.\n"+"\n".join(f"{dt.date.fromisoformat(d):%d/%m}: {a}h–{b}h, {s}, {km}" for d,a,b,s,km in report["rows"])+"\nFontes: "+"\n".join(report["sources"])+"\nSujeito a alterações. Consulte a RioSP antes de viajar. Envie para quem vai dirigir na Via Dutra nessa semana! @"+CHANNEL
    (OUT/"LEGENDA.txt").write_text(caption)
    monday=TODAY-dt.timedelta(days=TODAY.weekday())
    (OUT/"marker.txt").write_text("#SerraArarasSemana"+monday.strftime("%Y%m%d"))
if __name__=="__main__":
    if "--usar-consulta" in sys.argv:
        report=json.loads((OUT/"consulta.json").read_text())
        assert 0 <= (NOW-dt.datetime.fromisoformat(report["checked"])).total_seconds() < 900
        assert all(dt.datetime.combine(dt.date.fromisoformat(x[0]),dt.time(x[1]),TZ)>NOW for x in report["rows"])
    else: report=collect()
    if "--consultar" not in sys.argv: render(report)

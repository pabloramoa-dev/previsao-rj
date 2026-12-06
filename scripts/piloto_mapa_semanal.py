"""Piloto isolado: previsão real, mapas animados, vozes originais; não publica."""
import json, math, subprocess, os, datetime, wave
from pathlib import Path
import numpy as np
import requests
from scipy.interpolate import griddata
from PIL import Image, ImageDraw, ImageFont
from kokoro_onnx import Kokoro
from src.previsao_rj.render.characters.kokoro import garantir_modelo, estilo, normalizar_horario_para_voz, resample_44100
OUT=Path("output/weekly"); OUT.mkdir(parents=True,exist_ok=True)
W,H=1080,1920; FPS=30; SR=44100
DAYS=["2026-12-07","2026-12-08","2026-12-09","2026-12-10","2026-12-11"]
NAMES=["SEGUNDA","TERÇA","QUARTA","QUINTA","SEXTA"]
CITIES=[("Rio de Janeiro",-22.91,-43.17),("Niterói",-22.88,-43.10),("Nova Iguaçu",-22.76,-43.45),("Petrópolis",-22.51,-43.18),("Teresópolis",-22.41,-42.97),("Nova Friburgo",-22.28,-42.53),("Cabo Frio",-22.88,-42.02),("Macaé",-22.38,-41.78),("Campos",-21.75,-41.32),("Angra dos Reis",-23.01,-44.32),("Volta Redonda",-22.52,-44.10),("Itaperuna",-21.20,-41.89)]
grid=[(float(y),float(x)) for y in np.linspace(-23.6,-20.8,9) for x in np.linspace(-45,-40.7,13)]
points=grid+[(y,x) for _,y,x in CITIES]
S=requests.Session()
def get(url,params=None):
    r=S.get(url,params=params,timeout=80); r.raise_for_status(); return r.json()
data=[]
for i in range(0,len(points),25):
    chunk=points[i:i+25]
    p=dict(latitude=",".join(str(y) for y,x in chunk),longitude=",".join(str(x) for y,x in chunk),hourly="precipitation,wind_speed_10m,wind_direction_10m",daily="temperature_2m_min,temperature_2m_max,precipitation_sum",timezone="America/Sao_Paulo",start_date=DAYS[0],end_date=DAYS[-1],models="ecmwf_ifs025")
    rows=get("https://api.open-meteo.com/v1/forecast",p)
    data.extend(rows if isinstance(rows,list) else [rows])
assert len(data)==len(points)
assert all(r["daily"]["time"]==DAYS and len(r["hourly"]["time"])==120 for r in data)
assert all(all(v is not None for v in r["hourly"]["precipitation"]) for r in data)
(OUT/"dados_ecmwf.json").write_text(json.dumps({"points":points,"forecast":data,"source":"ECMWF IFS via Open-Meteo","collected_utc":datetime.datetime.now(datetime.timezone.utc).isoformat()},ensure_ascii=False))
geo=get("https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR",{"formato":"application/vnd.geo+json","qualidade":"intermediaria","intrarregiao":"UF"})
rj=get("https://servicodados.ibge.gov.br/api/v3/malhas/estados/33",{"formato":"application/vnd.geo+json","qualidade":"intermediaria","intrarregiao":"municipio"})
def rings(g):
    for f in g["features"]:
        geom=f["geometry"]; co=geom["coordinates"]
        if geom["type"]=="Polygon": yield co[0]
        elif geom["type"]=="MultiPolygon":
            for p in co: yield p[0]
polys=list(rings(geo)); mun=list(rings(rj))
state=get("https://servicodados.ibge.gov.br/api/v3/malhas/estados/33",{"formato":"application/vnd.geo+json","qualidade":"intermediaria"})
outline=list(rings(state))
cities=data[len(grid):]
daily=np.array([r["daily"]["precipitation_sum"] for r in cities],float)
mins=np.array([r["daily"]["temperature_2m_min"] for r in cities],float); maxs=np.array([r["daily"]["temperature_2m_max"] for r in cities],float)
assert np.isfinite(daily).all() and np.isfinite(mins).all() and np.isfinite(maxs).all()
wet=np.argmax(daily,axis=0); peak=int(np.argmax(daily.max(axis=0)))
phrases=["A semana no Rio de Janeiro, de segunda a sexta, tem mudanças no tempo. Acompanhe o mapa da previsão."]
for j in range(5):
    i=int(wet[j]); rain=round(daily[i,j]); lo=round(mins[-len(CITIES),j]); hi=round(maxs[0,j])
    phrases.append(f"{NAMES[j].capitalize()}-feira, na capital, entre {lo} e {hi} graus. Entre as cidades analisadas, {CITIES[i][0]} tem o maior acumulado previsto, de {rain} milímetros.")
phrases.append(f"O maior acumulado entre os pontos analisados aparece na {NAMES[peak].lower()}-feira. Siga o perfil e digite o nome da sua cidade para a previsão atualizada.")
model=Kokoro(*garantir_modelo())
voices=["pm_alex:0.82+pm_santa:0.18","pf_dora:0.85+af_heart:0.15"]
bounds=[0,6,15.6,25.2,34.8,44.4,54,60]
aud=[]
for i,txt in enumerate(phrases):
    v,sr=model.create(normalizar_horario_para_voz(txt),voice=estilo(model,voices[i%2]),speed=1.04 if i%2==0 else 1.02,lang="pt-br")
    v=resample_44100(np.asarray(v,dtype=np.float32),sr)
    n=int(round((bounds[i+1]-bounds[i])*SR))
    if len(v)>n-int(.15*SR):
        raw=OUT/f"audio{i}.wav"; fit=OUT/f"fit{i}.wav"
        with wave.open(str(raw),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(SR);w.writeframes((np.clip(v,-1,1)*30000).astype(np.int16).tobytes())
        factor=len(v)/(n-int(.15*SR))
        filters=[]
        while factor>2: filters.append("atempo=2");factor/=2
        filters.append(f"atempo={factor:.6f}")
        subprocess.run(["ffmpeg","-y","-loglevel","error","-i",str(raw),"-af",",".join(filters),str(fit)],check=True)
        with wave.open(str(fit),"rb") as w:v=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768
    aud.append(np.pad(v[:n],(0,max(0,n-len(v)))))
with wave.open(str(OUT/"narracao.wav"),"wb") as w:
    w.setnchannels(1);w.setsampwidth(2);w.setframerate(SR);w.writeframes((np.clip(np.concatenate(aud),-1,1)*30000).astype(np.int16).tobytes())
(OUT/"roteiro.txt").write_text("\n".join(phrases),encoding="utf-8")
# Mapa georreferenciado: acumulado previsto por hora, interpolado entre pontos ECMWF.
# Não é radar nem observação de raios.
F="/usr/share/fonts/truetype/dejavu/DejaVuSans"
def font(n,b=True):return ImageFont.truetype(F+("-Bold.ttf" if b else ".ttf"),n)
fonts={n:font(n) for n in (22,25,28,30,34,38,42,48,52,58,66,76)}
def txt(d,xy,s,n=30,fill="#edf5fb",anchor=None):d.text(xy,s,font=fonts[n],fill=fill,anchor=anchor,stroke_width=0)
M=840; MW=1080; MH=1150
xx=np.linspace(-45,-40.7,320); yy=np.linspace(-20.8,-23.6,230); X,Y=np.meshgrid(xx,yy)
G=np.array([(x,y) for y,x in grid])
hour=np.array([r["hourly"]["precipitation"] for r in data[:len(grid)]],float)
levels=np.array([0,.15,.5,1,2,5,10,20,40]); colors=np.array([[12,28,40],[20,57,85],[27,108,166],[36,170,196],[42,180,114],[198,207,62],[255,170,52],[228,67,68],[184,58,168]],float)
field=[]
for h in range(120):
    a=griddata(G,hour[:,h],(X,Y),method="linear",fill_value=0)
    rgb=np.stack([np.interp(a,levels,colors[:,c]) for c in range(3)],axis=-1)
    field.append(Image.fromarray(rgb.astype(np.uint8)))
# prepare base map at full geographic extent; animated camera crops actual map
BW,BH=1800,1500
def proj(lon,lat):return ((lon+45)/4.3*BW,(-20.8-lat)/2.8*BH)
base=Image.new("RGB",(BW,BH),"#102330"); bd=ImageDraw.Draw(base)
for ring in polys:
    if any(-46<x<-39 and -25<y<-19 for x,y,*_ in ring):
        bd.polygon([proj(p[0],p[1]) for p in ring],fill="#34434c",outline="#8396a5",width=3)
for ring in mun:bd.line([proj(p[0],p[1]) for p in ring],fill="#536674",width=2)
for ring in outline:bd.line([proj(p[0],p[1]) for p in ring],fill="#d9e7ef",width=5)
mask=Image.new("L",(BW,BH),0);md=ImageDraw.Draw(mask)
for ring in outline:md.polygon([proj(p[0],p[1]) for p in ring],fill=255)
def rain_layer(h):
    f=field[h].resize((BW,BH),Image.Resampling.BILINEAR)
    # Color low rain is subdued; outlines remain visible over forecast layer.
    a=np.array(f); b=np.array(base); alpha=np.clip((a.max(axis=2)-40)/130,0,.78)[...,None]
    img=Image.fromarray((a*alpha+b*(1-alpha)).astype(np.uint8));d=ImageDraw.Draw(img)
    for ring in outline:d.line([proj(p[0],p[1]) for p in ring],fill="#eef6f8",width=5)
    return img
cache={}
def layer(h):
    if h not in cache:
        cache[h]=rain_layer(h)
        if len(cache)>5:del cache[next(iter(cache))]
    return cache[h]
cmd=["ffmpeg","-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-i",str(OUT/"narracao.wav"),"-c:v","libx264","-threads","2","-preset","veryfast","-crf","21","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k","-t","60","-movflags","+faststart",str(OUT/"PREVISAO_RJ_SEMANA.mp4")]
proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
rng=np.random.default_rng(27); particles=rng.random((85,2))
for frame in range(60*FPS):
    t=frame/FPS; seg=min(6,int(np.searchsorted(bounds,t,side="right")-1));j=max(0,min(4,seg-1)); frac=np.clip((t-bounds[seg])/(bounds[seg+1]-bounds[seg]),0,1)
    hourpos=j*24+min(23,frac*23) if 1<=seg<=5 else (0 if seg==0 else 119)
    h=int(hourpos); nxt=min(119,h+1)
    m=Image.blend(layer(h),layer(nxt),hourpos-h) if nxt!=h else layer(h)
    # Pan and zoom are deterministic and synchronize with voice scene.
    ci=int(wet[j]); cx,cy=proj(CITIES[ci][2],CITIES[ci][1])
    z=1+(.40*math.sin(math.pi*frac)**2 if 1<=seg<=5 else 0)
    cw=BW/z;ch=BH/z; a=(z-1)/.4
    centerx=BW/2+(cx-BW/2)*a;centery=BH/2+(cy-BH/2)*a
    left=np.clip(centerx-cw/2,0,BW-cw);top=np.clip(centery-ch/2,0,BH-ch)
    m=m.crop((int(left),int(top),int(left+cw),int(top+ch))).resize((MW,MH),Image.Resampling.BILINEAR)
    im=Image.new("RGB",(W,H),"#091824");im.paste(m,(0,266));d=ImageDraw.Draw(im)
    d.rectangle((0,0,W,266),fill="#101f2d");txt(d,(54,55),"PREVISÃO RJ  /  SEMANA",42,"#81d9ef")
    txt(d,(54,114),"07 A 11 DE DEZEMBRO",58)
    txt(d,(54,190),("VISÃO GERAL" if seg==0 else "RESUMO SEMANAL" if seg==6 else f"{NAMES[j]}  •  {7+j:02d}/12  •  {h%24:02d}h"),38,"#ffdc85")
    def screen(x,y):return ((x-left)/cw*MW,(y-top)/ch*MH+266)
    # Partículas seguem vetor do ponto de grade mais próximo; não representam raios.
    for k,(px,py) in enumerate(particles):
        gi=min(len(grid)-1,int(py*9)*13+int(px*13));row=data[gi]["hourly"]
        sp=row["wind_speed_10m"][h] or 0; dr=math.radians((row["wind_direction_10m"][h] or 0)+180)
        vx=math.sin(dr);vy=-math.cos(dr); f=t*sp*.0006
        x=((px+vx*f)%1)*MW;y=266+((py+vy*f)%1)*MH
        d.line((x,y,x+vx*19,y+vy*19),fill="#a8b9c1",width=2)
    for idx,(name,lat,lon) in enumerate(CITIES):
        x,y=screen(*proj(lon,lat))
        if 45<x<1030 and 295<y<1370:
            # draw a subset to avoid overlaps, keep wettest always.
            if idx not in [0,3,5,6,8,9,10,11,ci]:continue
            d.ellipse((x-5,y-5,x+5,y+5),fill="#ffdb81" if idx==ci else "#f5f9ff")
            d.text((x+9,y-7),name,font=fonts[22],fill="#ffffff",stroke_width=3,stroke_fill="#11212f")
    d.rounded_rectangle((35,1324,1045,1400),radius=17,fill="#112331")
    txt(d,(55,1341),"CHUVA PREVISTA (mm/h)",25)
    for k,val in enumerate([.5,1,2,5,10,20]):
        x=410+k*98;co=tuple(int(q) for q in colors[np.where(levels==val)[0][0]])
        d.rectangle((x,1340,x+80,1357),fill=co);txt(d,(x+40,1363),str(val),22,anchor="mt")
    d.rectangle((0,1416,W,H),fill="#101f2d")
    txt(d,(54,1450),("BIRA" if seg%2==0 else "BIA")+"  •  PREVISÃO RJ",34,"#81d9ef")
    if 1<=seg<=5:
        txt(d,(54,1510),f"RIO   {round(mins[0,j])}° / {round(maxs[0,j])}°",58)
        txt(d,(54,1595),f"{CITIES[ci][0]}: {round(daily[ci,j])} mm no dia",38,"#ffdc85")
    else:
        txt(d,(54,1510),"5 DIAS DE PREVISÃO",58)
        txt(d,(54,1595),"Siga e comente sua cidade",38,"#ffdc85")
    for k,n in enumerate(NAMES):
        x=43+k*200;fill="#24748f" if k==j and 1<=seg<=5 else "#213541"
        d.rounded_rectangle((x,1680,x+191,1788),radius=14,fill=fill)
        txt(d,(x+95,1697),n,22,anchor="mt");txt(d,(x+95,1734),f"{round(maxs[0,k])}°",38,anchor="mt")
    txt(d,(54,1820),"ECMWF via Open-Meteo  •  limites IBGE",25)
    txt(d,(54,1860),"Previsão de modelo, não radar  |  consulte INMET",22,"#a9c2cf")
    if frame==420:im.save(OUT/"preview.png")
    proc.stdin.write(im.tobytes())
proc.stdin.close()
if proc.wait()!=0:raise RuntimeError("ffmpeg falhou")
subprocess.run(["ffprobe","-v","error","-show_entries","format=duration:stream=codec_type,width,height","-of","json",str(OUT/"PREVISAO_RJ_SEMANA.mp4")],check=True)

"""Piloto isolado: não acessa credenciais nem publica conteúdo."""
from pathlib import Path
import sys, json, subprocess, shutil, math, html, wave
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'hyperframes'))
from compor import apresentador_svg

OUT = ROOT / 'piloto_output'
PROJECT = OUT / 'composition'
ASSETS = PROJECT / 'assets'
ASSETS.mkdir(parents=True, exist_ok=True)
def run(args, **kwargs):
    subprocess.run([str(a) for a in args], check=True, **kwargs)

lines = [
    'Vai passar a virada no Rio? Confira os shows de Copacabana e Niterói e a previsão do tempo para a noite de trinta e um de dezembro.',
    'Em Copacabana, o Palco Rio começa às dezoito horas. Entre as atrações estão Djavan, Simone Mendes e Pedro Sampaio. A festa é gratuita.',
    'Na chegada de dois mil e vinte e sete, Copacabana terá doze minutos de fogos. A programação da cidade também se espalha por outros bairros.',
    'Em Niterói, a festa gratuita na Praia de Icaraí começa às dezenove horas, com Orquestra Aprendiz, Alceu Valença e Viradouro.',
    'A virada em Icaraí terá dezesseis minutos de fogos. Depois da meia-noite, João Gomes está previsto para subir ao palco à zero hora e vinte.',
    'E o tempo? Na cidade do Rio, a previsão consultada em vinte e oito de dezembro indica céu limpo e temperaturas entre vinte e oito e trinta graus, das nove às onze da noite. Essa previsão pode mudar até a virada.',
    'Salve a programação e compartilhe com quem vai passar o réveillon com você. Comente o nome da sua cidade ou bairro e siga o Previsão Rio.'
]
scenes = [
    ('RÉVEILLON', '2027', 'RIO DE JANEIRO', ['Shows + previsão do tempo', 'Copacabana • Niterói']),
    ('COPACABANA', '18h', 'PALCO RIO • 31 DEZ', ['Djavan', 'Simone Mendes', 'Pedro Sampaio', 'Entrada gratuita']),
    ('COPACABANA', '12 min', 'FOGOS À MEIA-NOITE', ['A virada na praia', 'Festas em outros bairros do Rio']),
    ('NITERÓI', '19h', 'PRAIA DE ICARAÍ • 31 DEZ', ['Orquestra Aprendiz', 'Alceu Valença', 'Viradouro', 'Entrada gratuita']),
    ('ICARAÍ', '0h20', 'JOÃO GOMES • 1 JAN', ['16 minutos de fogos na virada', 'Show após a meia-noite']),
    ('TEMPO NO RIO', '28–30°C', '31 DEZ • DAS 21h ÀS 23h', ['Tendência de céu limpo', 'Previsão consultada em 28/12', 'Pode mudar até a virada']),
    ('SUA VIRADA', 'SALVE', 'E COMPARTILHE', ['Com quem você vai passar?', 'Comente sua cidade ou bairro', 'Siga @previsaorj'])
]
caption = '''Réveillon 2027 no Rio de Janeiro: shows, fogos e previsão do tempo para a virada!\n\nEm Copacabana, o Palco Rio começa às 18h de 31 de dezembro, com atrações como Djavan, Simone Mendes e Pedro Sampaio. À meia-noite, estão previstos 12 minutos de fogos.\n\nEm Niterói, a festa gratuita na Praia de Icaraí começa às 19h, com Orquestra Aprendiz, Alceu Valença e Viradouro. A virada terá 16 minutos de fogos e João Gomes está previsto para 0h20 de 1º de janeiro.\n\nNa cidade do Rio, a previsão consultada em 28/12 indica céu limpo e 28°C a 30°C entre 21h e 23h de 31/12. Esses valores se referem à capital, e a previsão pode mudar até o evento.\n\nSalve e compartilhe com quem vai passar a virada com você. Comente sua cidade ou bairro e siga @previsaorj.\n\nProgramação consultada em 28/12/2026: Riotur e Prefeitura de Niterói. Horários sujeitos a alteração.\n'''
(OUT/'Legenda_Reveillon_RJ_2027.txt').write_text(caption, encoding='utf-8')
(OUT/'Roteiro_Reveillon_RJ_2027.txt').write_text('\n\n'.join(lines), encoding='utf-8')
script = OUT/'narracao.txt'
script.write_text('\n'.join(lines), encoding='utf-8')
run([sys.executable, ROOT/'src/previsao_rj/render/characters/kokoro.py', script, '--voz', 'pf_dora:0.85+af_heart:0.15', '--speed', '1.02', '--gap', '.3', '--out', ASSETS/'narracao.wav', '--seg-json', OUT/'segments.json'])
segs = json.loads((OUT/'segments.json').read_text())
with wave.open(str(ASSETS/'narracao.wav')) as w:
    sr=w.getframerate(); samples=np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float)/32768
dur=math.ceil((len(samples)/sr)*30)/30
assert 35 < dur <= 120, f'Duração fora do limite: {dur}'
shutil.copy(ROOT/'video/node_modules/gsap/dist/gsap.min.js', ASSETS/'gsap.min.js')
cards=[]; subtitles=[]
for i,(eyebrow,big,title,rows) in enumerate(scenes):
    cards.append(f'<section class="scene" id="s{i}"><div class="eyebrow">{eyebrow}</div><div class="big">{big}</div><h1>{title}</h1><div class="rule"></div><div class="rows">'+''.join(f'<div class="row">{r}</div>' for r in rows)+'</div></section>')
    words=lines[i].split(); weights=[max(2,len(w)) for w in words]; total=sum(weights); t=segs[i]['ini']; end=segs[i]['fim']-.3
    for j in range(0,len(words),6):
        duration=(end-segs[i]['ini'])*sum(weights[j:j+6])/total
        subtitles.append({'s':t,'e':t+duration,'text':' '.join(words[j:j+6])});t+=duration
cues=[]
for k in range(0,len(samples),int(sr/15)):
    rms=float(np.sqrt(np.mean(samples[k:k+int(sr/15)]**2)))
    cues.append([round(k/sr,3),round(min(1.1,max(.05,rms*8)),3)])
data=json.dumps({'dur':dur,'segs':segs,'subtitles':subtitles,'cues':cues},ensure_ascii=False)
template='''<!doctype html><html><head><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;font-family:Arial,sans-serif;color:#fff}#root{width:1080px;height:1920px;position:relative;overflow:hidden;background:radial-gradient(ellipse at 80% 15%,#154763 0%,#071b35 46%,#050c1c 100%)}
.halo{position:absolute;width:900px;height:900px;left:520px;top:-350px;border:2px solid #d7b56344;border-radius:50%;box-shadow:0 0 0 80px #d7b56308,0 0 0 160px #d7b56305}
.brand{position:absolute;left:70px;top:104px;font-size:29px;letter-spacing:4px;font-weight:800;color:#efd292}.date{position:absolute;right:82px;top:108px;font-size:25px;color:#c5d6e5}
.scene{position:absolute;left:70px;top:245px;width:900px;opacity:0}.eyebrow{font-size:44px;letter-spacing:6px;font-weight:800;color:#f5d28a}.big{font-size:142px;font-weight:900;letter-spacing:-5px;line-height:1.15;margin:24px 0;color:#fff}h1{font-size:44px;line-height:1.17;letter-spacing:1px;margin:18px 0 28px;font-weight:800}.rule{width:128px;height:7px;border-radius:4px;background:#efc36a;margin-bottom:32px}.rows{display:grid;gap:18px}.row{font-size:38px;line-height:1.18;background:#ffffff0a;border-left:4px solid #d7b563;padding:17px 22px;border-radius:0 16px 16px 0}
#avatar{position:absolute;left:30px;top:1070px;width:490px;height:660px}#avatar svg{width:490px;height:660px}.side{position:absolute;left:560px;top:1185px;width:360px}.side .kicker{font-size:23px;letter-spacing:4px;color:#efd292}.side .word{font-size:62px;line-height:1.08;font-weight:800;margin:20px 0}.side .small{font-size:27px;line-height:1.4;color:#bdd1e3}
#caption{position:absolute;left:72px;top:1590px;width:890px;min-height:132px;background:#05101fed;border:1px solid #d7b56355;border-radius:20px;padding:24px 28px;text-align:center;font-size:42px;line-height:1.18;font-weight:700;display:flex;align-items:center;justify-content:center}
.footer{position:absolute;left:72px;top:1775px;font-size:23px;line-height:1.5;color:#a8c0d6}.bar{position:absolute;left:0;bottom:0;height:8px;background:#edc477;transform-origin:left; width:1080px}
</style><script src="assets/gsap.min.js"></script></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="__DUR__" data-width="1080" data-height="1920">
<div class="halo"></div><div class="brand">PREVISÃO RIO</div><div class="date">31 DEZ 2026 → 2027</div>
__CARDS__<div id="avatar">__AVATAR__</div><div class="side"><div class="kicker">ESPECIAL DA VIRADA</div><div class="word">SHOWS<br>+ TEMPO</div><div class="small">Copacabana<br>Niterói</div></div><div id="caption"></div><div class="footer">@previsaorj • Informações consultadas em 28/12/2026<br>Programação: Riotur e Prefeitura de Niterói</div><div class="bar"></div>
<audio src="assets/narracao.wav" data-start="0" data-duration="__DUR__" data-track-index="20" data-volume="1"></audio></div>
<script>
const D=__DATA__;window.__timelines=window.__timelines||{};const tl=gsap.timeline({paused:true});
D.segs.forEach((s,i)=>{tl.set('#s'+i,{opacity:1},s.ini);tl.fromTo('#s'+i,{y:24},{y:0,duration:.3,ease:'power2.out',immediateRender:false},s.ini);if(i<D.segs.length-1)tl.set('#s'+i,{opacity:0},s.fim);});
D.subtitles.forEach(s=>{tl.set('#caption',{textContent:s.text},s.s);});
D.cues.forEach(c=>tl.set('#ap-boca-abre',{scaleY:c[1],scaleX:.75+.25*c[1],svgOrigin:'0 0'},c[0]));
for(let t=1.7;t<D.dur;t+=3.5){tl.set('#ap-palp',{opacity:1},t);tl.set('#ap-palp',{opacity:0},t+.12)}
tl.to('#ap-cabeca',{y:-3,duration:1.2,yoyo:true,repeat:Math.floor(D.dur/1.2)-1,ease:'sine.inOut'},0);
tl.fromTo('.bar',{scaleX:0},{scaleX:1,duration:D.dur,ease:'none'},0);window.__timelines.main=tl;
</script></body></html>'''
template=template.replace('__DUR__',str(dur)).replace('__CARDS__',''.join(cards)).replace('__AVATAR__',apresentador_svg('bia')).replace('__DATA__',data)
(PROJECT/'index.html').write_text(template, encoding='utf-8')
cli=ROOT/'video/node_modules/hyperframes/bin/hyperframes.mjs'
run(['node',cli,'render',PROJECT,'--output',OUT/'render.mp4','--quality','standard','--workers','2'])
mp4=OUT/'Piloto_Reveillon_RJ_2027.mp4'
run(['ffmpeg','-y','-v','error','-i',OUT/'render.mp4','-c:v','libx264','-profile:v','main','-level','4.0','-preset','fast','-crf','20','-pix_fmt','yuv420p','-r','30','-c:a','aac','-b:a','160k','-ar','48000','-movflags','+faststart',mp4])
(OUT/'render.mp4').unlink()
run(['ffmpeg','-y','-v','error','-ss','0.7','-i',mp4,'-frames:v','1','-q:v','2',OUT/'Capa_Reveillon_RJ_2027.jpg'])
for i,s in enumerate(segs):
    run(['ffmpeg','-y','-v','error','-ss',str(s['ini']+1),'-i',mp4,'-frames:v','1','-vf','scale=540:960',OUT/f'qa_{i}.jpg'])
probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(mp4)]))
v=next(s for s in probe['streams'] if s['codec_type']=='video');a=next(s for s in probe['streams'] if s['codec_type']=='audio')
assert (v['width'],v['height'],v['avg_frame_rate'])==(1080,1920,'30/1')
assert abs(float(probe['format']['duration'])-dur)<.2
(OUT/'manifest.json').write_text(json.dumps({'publication':False,'character':'bia','duration':dur,'sources':['https://www.riotur.rio/noticias/rio-reveillon-2027','https://sites.niteroi.rj.gov.br/reveillon/'],'weather':'Consulta em 28/12/2026; Rio 31/12 21h 30°C, 22h 29°C, 23h 28°C; céu limpo','probe':probe},ensure_ascii=False,indent=2))
print('PILOTO CONCLUÍDO',dur,flush=True)

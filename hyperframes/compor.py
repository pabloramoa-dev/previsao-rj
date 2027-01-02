# -*- coding: utf-8 -*-
"""
compor.py — transforma o pacote.json (roteiro + tempos + boca + palavras) no
index.html do HyperFrames do @previsaorj.

Tudo aqui é determinístico: nada de Math.random, Date.now ou rede. As posições
"aleatórias" (nuvens, gotas, janelas dos prédios) saem de um gerador com semente
fixa em Python e entram no HTML já como números.

Camadas (de trás pra frente):
  1. CENAS (.scene)  — abertura -> número(s) -> quadro das cinco regiões ->
                       alerta -> frase -> cta, com glitch / whip-pan / flash
  2. OVERLAY FIXO    — HUD de telejornal, Bira ou Bia (SVG animado) atrás da
                       bancada, ticker, lower third, legenda karaokê e o card
                       "Seguir" (sub-composição compositions/instagram-follow)
  3. TEXTURA         — grão de filme e vinheta
"""
import html
import json
import random
import re

W, H = 1080, 1920
INK = "#122E43"       # azul-marinho do elenco RJ
NAVY2 = "#0b1a28"
TEAL = "#007F87"
RED = "#d63a2f"
YEL = "#FFD166"
OFF = "#f4f1e8"
PT = "#10202e"

TITULOS = {'rio_antes_de_sair': 'RIO ANTES DE SAIR', 'chove_onde': 'O TEMPO MUDA ONDE?',
           'vai_dar_praia': 'VAI DAR PRAIA?', 'fim_de_semana': 'SEU FIM DE SEMANA',
           'vai_ao_jogo': 'VAI AO JOGO?', 'amanha_no_rio': 'AMANHÃ NO RIO'}

CEUS = {  # topo, meio, morros, mar
    "sol": ("#2f8fd8", "#bfe6f7", "#3f7a5c", "#2f9bc0"),
    "calor": ("#f07a32", "#ffd9a0", "#5f7a4a", "#3a9fb8"),
    "nublado": ("#7f8e9c", "#d3dae0", "#56705f", "#6f98aa"),
    "chuva": ("#4c5a6b", "#8e9aa6", "#46604f", "#5d7d8c"),
    "tempestade": ("#232a38", "#5c6474", "#34463f", "#45606c"),
    "frio": ("#8fb1c9", "#e7eef3", "#5f8270", "#6aa6bd"),
}
MOUTH = {"X": 0.06, "A": 0.1, "B": 0.35, "C": 0.6, "D": 1.0, "E": 0.7,
         "F": 0.3, "G": 0.3, "H": 0.45}
APRESENTADOR = {
    'bira': {'nome': 'BIRA', 'cargo': 'TEMPO NO RIO E REGIÃO', 'pele': '#A96D49',
             'camisa': TEAL, 'logo': '#ffffff', 'kicker': 'PREVISÃO DAS 6H'},
    'bia': {'nome': 'BIA', 'cargo': 'O TEMPO DE AMANHÃ NO RIO', 'pele': '#C78359',
            'camisa': '#F0B94D', 'logo': INK, 'kicker': 'PREVISÃO DAS 18H'},
}


def esc(s):
    return html.escape(str(s), quote=True)


# ------------------------------------------------------- Bira / Bia (SVG) ---
# Coordenadas no SVG: cotovelo, mão e ponta do indicador. O ombro (353,428)
# é fixo. A interpolação sem overshoot mantém o braço do lado direito, fora
# da cabeça e do pescoço. A pose neutra tem o antebraço para baixo.
BRACO_D_POSES = {
    "repouso": (381, 484, 399, 546, 399, 546),
    "alto": (411, 474, 453, 414, 484, 382),
    "medio": (414, 475, 470, 434, 510, 415),
    "baixo": (414, 482, 478, 457, 516, 463),
}


def apresentador_svg(nome):
    """Bira / Bia redesenhados em SVG a partir do rj_cast.py
    (Manim): 1 unidade = 150 px, cabeça centrada em (260, 230)."""
    c = APRESENTADOR[nome]
    bia = nome == 'bia'
    u, cx, cy = 150, 260, 230
    pele, camisa, cabelo = c['pele'], c['camisa'], '#392D32'
    sw = 8

    def X(x):
        return cx + u * x

    def Y(y):
        return cy - u * (y - 1.5)

    def rect(xc, yc, w, h, r, fill, extra=""):
        return (f'<rect x="{X(xc - w / 2):.1f}" y="{Y(yc + h / 2):.1f}" width="{u * w:.1f}" '
                f'height="{u * h:.1f}" rx="{u * r:.1f}" fill="{fill}" stroke="{INK}" '
                f'stroke-width="{sw}" {extra}/>')

    def circ(x, y, r, fill, extra=""):
        return (f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{u * r:.1f}" fill="{fill}" '
                f'stroke="{INK}" stroke-width="{sw}" {extra}/>')

    cabelo_tras = rect(0, 1.2, 1.95, 2.1, .65, cabelo) if bia else ''
    fios = [(-.57, 2.27, .34), (-.2, 2.42, .4), (.23, 2.41, .37), (.57, 2.22, .3)]
    if bia:
        fios.append((.85, 2.33, .45))
    cab = ''.join(circ(x, y, r, cabelo) for x, y, r in fios)
    if bia:
        cab += (f'<line x1="{X(.61):.1f}" y1="{Y(2.44):.1f}" x2="{X(.88):.1f}" y2="{Y(2.57):.1f}" '
                f'stroke="{TEAL}" stroke-width="14" stroke-linecap="round"/>')
    olhos = ''
    for x in (-.34, .34):
        olhos += (f'<ellipse cx="{X(x):.1f}" cy="{Y(1.55):.1f}" rx="{u * .175:.1f}" ry="{u * .215:.1f}" '
                  f'fill="#ffffff" stroke="{INK}" stroke-width="{sw}"/>')
    pupilas = ''.join(
        f'<g class="pupila"><circle cx="{X(x + .025):.1f}" cy="{Y(1.54):.1f}" r="{u * .085:.1f}" fill="{INK}"/>'
        f'<circle cx="{X(x + .05):.1f}" cy="{Y(1.58):.1f}" r="{u * .025:.1f}" fill="#ffffff"/></g>'
        for x in (-.34, .34))
    palp = ''.join(
        f'<ellipse cx="{X(x):.1f}" cy="{Y(1.55):.1f}" rx="{u * .19:.1f}" ry="{u * .23:.1f}" fill="{pele}"/>'
        f'<line x1="{X(x - .15):.1f}" y1="{Y(1.52):.1f}" x2="{X(x + .15):.1f}" y2="{Y(1.52):.1f}" '
        f'stroke="{INK}" stroke-width="7" stroke-linecap="round"/>' for x in (-.34, .34))
    sob = ''.join(
        f'<line id="ap-sob{lado}" x1="{X(x - .16):.1f}" y1="{Y(1.92):.1f}" x2="{X(x + .16):.1f}" '
        f'y2="{Y(1.95):.1f}" stroke="{INK}" stroke-width="12" stroke-linecap="round"/>'
        for lado, x in (('E', -.34), ('D', .34)))
    # braços: ombro -> mão (o direito da tela é o que aponta pro telão)
    braco = {}
    for lado, s in (('E', -1), ('D', 1)):
        ox, oy, mx, my = X(s * .62), Y(.18), X(s * 1.05), Y(-.73)
        braco[lado] = (f'<g id="ap-braco{lado}"><line x1="{ox:.1f}" y1="{oy:.1f}" x2="{mx:.1f}" y2="{my:.1f}" '
                       f'stroke="{INK}" stroke-width="44" stroke-linecap="round"/>'
                       f'<line x1="{ox:.1f}" y1="{oy:.1f}" x2="{mx:.1f}" y2="{my:.1f}" '
                       f'stroke="{camisa}" stroke-width="30" stroke-linecap="round"/>'
                       f'{circ(s * 1.05, -.73, .22, pele)}</g>')
    # Cotovelo articulado e indicador: nunca girar o grupo inteiro.
    ex, ey, hx, hy, fx, fy = BRACO_D_POSES["repouso"]
    caminho = f"M353 428 L{ex} {ey} L{hx} {hy}"
    dedo = f"M{hx} {hy} L{fx} {fy}"
    braco['D'] = (f'<g id="ap-bracoD"><path class="ap-segmentoD" d="{caminho}" fill="none" '
                  f'stroke="{INK}" stroke-width="44" stroke-linecap="round" stroke-linejoin="round"/>'
                  f'<path class="ap-segmentoD" d="{caminho}" fill="none" stroke="{camisa}" '
                  f'stroke-width="30" stroke-linecap="round" stroke-linejoin="round"/>'
                  f'<g id="ap-dedo" opacity="0"><path class="ap-indicadorD" d="{dedo}" stroke="{INK}" stroke-width="22" stroke-linecap="round"/>'
                  f'<path class="ap-indicadorD" d="{dedo}" stroke="{pele}" stroke-width="13" stroke-linecap="round"/></g>'
                  f'<circle id="ap-maoD" cx="{hx}" cy="{hy}" r="24" fill="{pele}" stroke="{INK}" stroke-width="7"/></g>')
    ombro_d = f'{X(.62):.1f} {Y(.18):.1f}'
    mx, my = X(0), Y(1.04)
    return f'''
<svg id="ap-svg" viewBox="0 0 520 700" width="520" height="700" style="overflow:visible" xmlns="http://www.w3.org/2000/svg" data-ombro="{ombro_d}" data-ombro-e="{X(-.62):.1f} {Y(.18):.1f}">
 <g id="ap-corpo">
  {cabelo_tras}
  {braco["E"]}
  {rect(0, -.38, 1.55, 1.65, .32, camisa)}
  <path d="M{X(-.26):.1f} {Y(.42):.1f} L{X(0):.1f} {Y(.12):.1f} L{X(.26):.1f} {Y(.42):.1f}" fill="none" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/>
  <text x="{X(.36):.1f}" y="{Y(-.24):.1f}" text-anchor="middle" font-family="BarlowC" font-size="44" fill="{c["logo"]}">RJ</text>
  {braco["D"]}
 </g>
 <g id="ap-cabeca">
  {rect(0, .55, .47, .58, .16, pele)}
  {circ(-.86, 1.45, .18, pele)}{circ(.86, 1.45, .18, pele)}
  {rect(0, 1.5, 1.72, 1.9, .67, pele)}
  {cab}
  {olhos}
  <g id="ap-pupilas">{pupilas}</g>
  <g id="ap-palp" opacity="0">{palp}</g>
  {sob}
  <path d="M{X(.01):.1f} {Y(1.42):.1f} Q{X(.16):.1f} {Y(1.32):.1f} {X(.13):.1f} {Y(1.22):.1f}" fill="none" stroke="#754A38" stroke-width="6" stroke-linecap="round"/>
  <path d="M{mx - 33:.1f} {my - 4:.1f} Q{mx:.1f} {my + 22:.1f} {mx + 33:.1f} {my - 4:.1f}" fill="none" stroke="{INK}" stroke-width="8" stroke-linecap="round"/>
  <g id="ap-boca" transform="translate({mx:.1f},{my + 4:.1f})">
   <g id="ap-boca-abre"><ellipse cx="0" cy="0" rx="32" ry="26" fill="#5b1f1f" stroke="{INK}" stroke-width="7"/>
    <ellipse cx="0" cy="12" rx="17" ry="8" fill="#c0504d"/></g>
  </g>
 </g>
</svg>'''


def nuvem_rj_svg(tam=220):
    """Mascote Nuvem RJ (rj_cast.nuvem) para o telão e o card."""
    return f'''<svg viewBox="-120 -90 240 170" width="{tam}" height="{tam * 170 / 240:.0f}" xmlns="http://www.w3.org/2000/svg">
 <g fill="#F4FAFD" stroke="{INK}" stroke-width="9" stroke-linejoin="round">
  <path d="M-100 20 A42 42 0 0 1 -60 -42 A57 57 0 0 1 48 -50 A43 43 0 0 1 98 6 A28 28 0 0 1 81 47 L-81 47 A28 28 0 0 1 -100 20 Z"/></g>
 <circle cx="-25" cy="-7" r="9" fill="{INK}"/><circle cx="25" cy="-7" r="9" fill="{INK}"/>
 <path d="M-17 14 Q0 30 17 14" fill="none" stroke="{INK}" stroke-width="7" stroke-linecap="round"/>
</svg>'''


# ------------------------------------------------------------- cenário ---
def paisagem(ceu, uid, com_sol=True):
    """Telão com a paisagem do Rio: Corcovado, Pão de Açúcar com o bondinho,
    prédios da orla, o mar e o calçadão de ondas. O céu é o tempo do dia."""
    topo, meio, morro, mar = CEUS.get(ceu, CEUS["sol"])
    rng = random.Random(sum(map(ord, uid)) * 7 + 11)
    ncl = {"sol": 3, "calor": 2, "nublado": 6, "chuva": 7, "tempestade": 7, "frio": 4}.get(ceu, 3)
    cor_n = {"chuva": "#b7c1cb", "tempestade": "#6d7686", "nublado": "#eef1f4"}.get(ceu, "#ffffff")
    nuvens = []
    for _ in range(ncl):
        x, y, s = rng.randint(-80, 900), rng.randint(230, 560), rng.uniform(0.8, 1.5)
        nuvens.append(
            f'<g class="{uid}-nuvem" data-dx="{rng.choice([-1, 1]) * rng.randint(40, 90)}" '
            f'transform="translate({x},{y}) scale({s:.2f})">'
            f'<ellipse cx="60" cy="40" rx="60" ry="34" fill="{cor_n}"/>'
            f'<ellipse cx="120" cy="30" rx="56" ry="42" fill="{cor_n}"/>'
            f'<ellipse cx="170" cy="46" rx="44" ry="28" fill="{cor_n}"/>'
            f'<rect x="20" y="44" width="190" height="30" rx="15" fill="{cor_n}"/></g>')
    sol = ""
    if com_sol and ceu in ("sol", "calor", "frio"):
        raios = "".join(f'<rect x="-8" y="-190" width="16" height="54" rx="8" fill="#ffd34e" '
                        f'transform="rotate({a})"/>' for a in range(0, 360, 30))
        sol = (f'<g transform="translate(850,400)"><g class="{uid}-raios">{raios}</g>'
               f'<circle r="118" fill="#ffd34e" stroke="#e8a93a" stroke-width="8"/></g>')
    chuva = ""
    if ceu in ("chuva", "tempestade"):
        linhas = []
        for _ in range(70):
            x, y = rng.randint(-100, 1100), rng.randint(0, 1500)
            linhas.append(f'<line x1="{x}" y1="{y}" x2="{x - 14}" y2="{y + 52}" stroke="#dbe9f5" '
                          f'stroke-width="4" stroke-linecap="round" opacity="0.75"/>')
        chuva = f'<g class="{uid}-chuva">{"".join(linhas)}</g>'
    predios = []
    x = -10
    while x < 1090:
        w, h = rng.randint(60, 110), rng.randint(90, 230)
        cor = rng.choice(["#e9e2d3", "#d9d3c4", "#f2ede2", "#cfd6d8"])
        jan = "".join(f'<rect x="{x + 12 + j * 22}" y="{1290 - h + 16 + k * 30}" width="12" height="16" fill="#8fa9b8"/>'
                      for k in range(max(1, h // 30 - 1)) for j in range(max(1, (w - 16) // 22)))
        predios.append(f'<rect x="{x}" y="{1290 - h}" width="{w}" height="{h + 30}" fill="{cor}" stroke="{PT}" stroke-width="4"/>{jan}')
        x += w + rng.randint(-4, 6)
    onda = "M0 1395 " + " ".join(f"Q{45 + 90 * k} {1375 if k % 2 == 0 else 1415} {90 + 90 * k} 1395" for k in range(13))
    return f'''
<svg class="paisagem" viewBox="0 0 1080 1920" width="1080" height="1920" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="none">
 <defs><linearGradient id="{uid}-g" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="{topo}"/><stop offset="0.6" stop-color="{meio}"/></linearGradient></defs>
 <rect width="1080" height="1920" fill="url(#{uid}-g)"/>
 {sol}
 {"".join(nuvens)}
 <path d="M-20 1180 L60 1080 C110 1010 150 930 200 900 L226 892 C260 920 300 1010 360 1080 L470 1180 Z" fill="{morro}" stroke="{PT}" stroke-width="5"/>
 <g transform="translate(213,846)" fill="{PT}"><rect x="-6" y="0" width="12" height="48"/><rect x="-30" y="10" width="60" height="9"/></g>
 <path d="M640 1180 C660 1110 700 1080 760 1075 C800 1078 820 1110 832 1150 L850 1180 Z" fill="{morro}" stroke="{PT}" stroke-width="5"/>
 <path d="M840 1180 C850 1050 880 930 950 905 C1010 900 1040 990 1060 1180 Z" fill="{morro}" stroke="{PT}" stroke-width="5"/>
 <path d="M770 1078 L948 908" stroke="{PT}" stroke-width="3"/>
 <g class="{uid}-bonde"><rect x="842" y="985" width="30" height="20" rx="4" fill="{RED}" stroke="{PT}" stroke-width="3"/></g>
 <rect x="0" y="1170" width="1080" height="140" fill="{mar}"/>
 <path class="{uid}-mar" d="M-60 1205 q30 -12 60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0 t60 0" fill="none" stroke="#e8f6fb" stroke-width="5" opacity="0.8"/>
 {"".join(predios)}
 <rect x="0" y="1310" width="1080" height="610" fill="#f7f3ea"/>
 <path d="{onda}" fill="none" stroke="{PT}" stroke-width="22"/>
 <path d="{onda.replace("1395", "1475").replace("1375", "1455").replace("1415", "1495")}" fill="none" stroke="{PT}" stroke-width="22"/>
 {chuva}
</svg>'''


# --------------------------------------------------------------- cenas ---
def _scene(cena, p, bg, miolo):
    return (f'<div id="{cena["id"]}" class="scene clip" data-start="0" data-duration="{p["dur"]}" '
            f'data-track-index="1" style="background-color:{bg}">{miolo}</div>')


def _lugar(b):
    """Carimbo do número: o lugar citado na fala (dado do roteiro, nunca inventado)."""
    leg = b["legenda"]
    m = re.search(r"separam (.+?) de (.+?)[.]", leg)
    if m:
        return f"{m.group(1)} × {m.group(2)}"
    m = re.search(r"\b(?:na|no|em|nos|nas|Na|No|Em|Nos|Nas) ([A-ZÁÉÍÓÚÂÊÔ][\wÀ-ú' ]+?)(?:[,.]|$)", leg)
    return m.group(1) if m else ""


def tema_visual(b):
    d = b.get("dados") or {}
    if d.get("tema"):
        return d["tema"]
    txt = (" ".join(str(d.get(k, "")) for k in ("sub", "titulo", "detalhe")) + " " + b.get("legenda", b.get("fala", ""))).lower()
    if "sem chuva" in txt or "não há chuva" in txt:
        return "seco"
    if "granizo" in txt:
        return "granizo"
    if "ciclone" in txt:
        return "ciclone"
    if "temporal" in txt or "trovoada" in txt:
        return "temporal"
    if "rajada" in txt or "vento" in txt or "km/h" in txt:
        return "vento"
    if "umidade" in txt:
        return "umidade"
    if "chuva" in txt or "milímetro" in txt or " mm" in txt:
        return "chuva"
    if "frio" in txt or "mínima" in txt:
        return "frio"
    if "calor" in txt or "máxima" in txt:
        return "calor"
    if "graus" in txt or "temperatura" in txt:
        return "temperatura"
    if "sol" in txt or "tempo firme" in txt:
        return "sol"
    if "nublado" in txt or "nuvens" in txt:
        return "nublado"
    return "tempo"


def icone_tempo(tema, tamanho=200):
    # SVG vetorial local: não depende de emojis, fontes ou serviços externos.
    nuvem = '<path d="M25 60 Q13 47 30 38 Q35 18 56 28 Q72 10 84 33 Q105 32 103 53 Q101 65 87 65 H35 Q25 65 25 60Z" fill="#dbeafe" stroke="#10263b" stroke-width="4"/>'
    sol = '<g stroke="#facc15" stroke-width="5" stroke-linecap="round"><path d="M60 4v12M60 104v12M4 60h12M104 60h12M20 20l9 9M91 91l9 9M20 100l9-9M91 29l9-9"/></g><circle cx="60" cy="60" r="29" fill="#facc15" stroke="#f59e0b" stroke-width="4"/>'
    term = '<rect x="49" y="12" width="22" height="71" rx="11" fill="white" stroke="#10263b" stroke-width="4"/><circle cx="60" cy="90" r="20" fill="{cor}" stroke="#10263b" stroke-width="4"/><path d="M60 32V91" stroke="{cor}" stroke-width="11" stroke-linecap="round"/><path d="M77 25h10M77 43h10M77 61h10" stroke="white" stroke-width="4" stroke-linecap="round"/>'
    if tema in ("chuva", "temporal", "granizo"):
        desenho = nuvem + '<g class="nu-gotas" stroke="#60a5fa" stroke-width="6" stroke-linecap="round"><path d="M35 78l-7 16M57 78l-7 16M82 78l-7 16M100 78l-7 16"/></g>'
        if tema == "granizo":
            desenho = nuvem + '<g fill="#dbeafe" stroke="#60a5fa" stroke-width="3"><circle cx="32" cy="80" r="6"/><circle cx="55" cy="94" r="7"/><circle cx="78" cy="80" r="6"/><circle cx="97" cy="98" r="5"/></g>'
        if tema == "temporal":
            desenho += '<path d="M61 63L48 87h15L51 111l30-34H65l12-14Z" fill="#facc15" stroke="#10263b" stroke-width="2"/>'
    elif tema == "ciclone":
        desenho = '<g fill="none" stroke="#dbeafe" stroke-width="7" stroke-linecap="round"><path d="M20 38C45 1 101 12 99 51S55 95 42 65S77 37 76 57"/><path d="M100 82C75 119 19 108 21 69S65 25 78 55"/></g>'
    elif tema == "vento":
        desenho = '<g fill="none" stroke="#93c5fd" stroke-width="7" stroke-linecap="round"><path d="M10 37H83q23 0 16-15q-7-12-20-3M10 60h98M10 82h62q22 0 16 15q-7 12-20 4"/></g>'
    elif tema == "umidade":
        desenho = '<path d="M60 8Q25 48 25 73a35 35 0 0 0 70 0Q95 48 60 8Z" fill="#60a5fa" stroke="#dbeafe" stroke-width="4"/><g stroke="white" stroke-width="5"><path d="M45 83l30-30"/><circle cx="47" cy="57" r="7" fill="none"/><circle cx="73" cy="81" r="7" fill="none"/></g>'
    elif tema in ("temperatura", "calor", "frio"):
        desenho = term.format(cor="#60a5fa" if tema == "frio" else "#ef4444" if tema == "calor" else "#f59e0b")
    elif tema == "sol":
        desenho = sol
    elif tema == "seco":
        desenho = nuvem + '<path d="M30 105L92 73" stroke="#facc15" stroke-width="7" stroke-linecap="round"/>'
    else:
        desenho = nuvem
    return f'<svg viewBox="0 0 120 120" width="{tamanho}" height="{tamanho}" style="vertical-align:middle" aria-hidden="true">{desenho}</svg>'


def icone_local(c):
    from math import isfinite
    mm = c.get("chuva_mm", c.get("rain_mm"))
    prob = c.get("prob_chuva", c.get("rain_probability_pct"))
    nuvens = c.get("nuvens", c.get("cloud_cover_pct"))
    def valido(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v)
    if (valido(mm) and mm >= 1) or (valido(prob) and prob >= 60):
        tema = "chuva"
    elif valido(nuvens):
        tema = "sol" if nuvens < 25 else "nublado"
    else:
        tema = "temperatura"
    return icone_tempo(tema, 38)


def cena_abertura(p, cena, bat):
    b = bat[cena["batidas"][0]]
    titulo = b.get("legenda", b.get("fala", "")).rstrip(".").upper()
    palavras = "".join(f'<span class="ab-w">{esc(w)}</span> ' for w in titulo.split())
    quando = "AMANHÃ" if p["formato"] == "amanha_no_rio" else "HOJE"
    from datetime import date
    d = date.fromisoformat(p["data_previsao"])
    meses = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
    miolo = f'''{paisagem(p["ceu"], "ab")}
 <div class="ab-kicker"><span class="tag tag-red">{esc("PREVISÃO DAS " + str(int(p["hora"].split(":")[0])) + "H")}</span>
  <span class="tag tag-yel">{quando} · {d.day:02d} {meses[d.month - 1]}</span></div>
 <div class="ab-placa"></div>
 <div class="ab-titulo" data-qa-bounds><div class="ab-texto">{palavras}</div></div>
 <div class="ab-mascote" data-qa-bounds>{icone_tempo(tema_visual(b), 76)}</div>'''
    return _scene(cena, p, CEUS.get(p["ceu"], CEUS["sol"])[0], miolo)


def cena_numero(p, cena, bat):
    b = bat[cena["batidas"][0]]
    d = b["dados"]
    num = str(d.get("numero", ""))
    digitos = "".join(ch for ch in num if ch.isdigit() or ch in ",.-")
    sufixo = num[len(digitos):] if num.startswith(digitos) else ""
    chuva = "%" in sufixo or "CHUVA" in d.get("sub", "").upper()
    sid = cena["id"]
    if chuva:
        icone = ('<svg viewBox="-150 -150 300 300" width="250" height="250"><g>'
                 '<ellipse cx="-40" cy="-20" rx="80" ry="56" fill="#dfe6ee" stroke="#10202e" stroke-width="8"/>'
                 '<ellipse cx="40" cy="-34" rx="74" ry="64" fill="#dfe6ee" stroke="#10202e" stroke-width="8"/>'
                 '<rect x="-110" y="-10" width="220" height="56" rx="28" fill="#dfe6ee"/></g>'
                 f'<g class="nu-gotas">' + "".join(
                     f'<line x1="{x}" y1="70" x2="{x - 10}" y2="112" stroke="#8fd0ff" stroke-width="12" stroke-linecap="round"/>'
                     for x in (-70, -25, 20, 65)) + '</g></svg>')
        bg = "#2b3a4f"
    else:
        icone = ('<svg viewBox="-150 -150 300 300" width="250" height="250"><g class="nu-raios">'
                 + "".join(f'<rect x="-9" y="-140" width="18" height="46" rx="9" fill="#ffd34e" transform="rotate({a})"/>'
                           for a in range(0, 360, 30))
                 + '</g><circle r="86" fill="#ffd34e" stroke="#e8a93a" stroke-width="8"/>'
                 '<rect x="-16" y="-60" width="32" height="96" rx="16" fill="#ffffff" stroke="#10202e" stroke-width="7"/>'
                 '<circle cx="0" cy="44" r="28" fill="#d63a2f" stroke="#10202e" stroke-width="7"/>'
                 '<rect x="-7" y="-20" width="14" height="60" fill="#d63a2f"/></svg>')
        bg = "#1f6fb0"
    icone = icone_tempo(tema_visual(b), 250)
    lugar = d.get("local") or _lugar(b)
    carimbo = (f'<div class="nu-carimbo" data-layout-allow-overlap="true"><span>{esc(lugar.upper())}</span></div>'
               if lugar else "")
    miolo = f'''{paisagem(p["ceu"], "n" + sid, com_sol=False)}
 <div class="nu-veu"></div>
 <div class="nu-icone">{icone}</div>
 <div class="nu-rot" data-layout-allow-overlap="true">{esc(d.get("sub", ""))}</div>
 <div class="nu-val"><span class="nu-dig" data-alvo="{esc(digitos or 0)}">{esc(digitos or num)}</span><span class="nu-suf">{esc(sufixo)}</span></div>
 {carimbo}'''
    return _scene(cena, p, bg, miolo)


def _metricas_giro(c, metric):
    """Giro pelo estado: a região no lugar de volume e rajadas."""
    return (f'<span>{esc(c["regiao"].upper())}</span>'
            f'<span>CHUVA <b>{metric(c, "prob_chuva", "%")}</b></span>')


def _so_letras(s):
    import unicodedata
    plano = unicodedata.normalize("NFD", str(s).casefold())
    return "".join(c for c in plano if c.isalnum())


def horarios_das_cidades(cidades, palavras, batidas, fim):
    """Quando cada cidade do quadro é falada: lista de (início, fim) ou None.

    Casa o nome COMPLETO ("Rio Bonito" não acende "Rio das Ostras") e os nomes
    mais longos primeiro. A cidade fica acesa até a seguinte ser falada."""
    ditas = [w for w in palavras if w.get("b") in batidas]
    textos = [_so_letras(w["w"]) for w in ditas]
    livres = [True] * len(ditas)
    inicio = [None] * len(cidades)
    nomes = [[t for t in map(_so_letras, str(c.get("nome") or "").split()) if t] for c in cidades]
    for k in sorted(range(len(cidades)), key=lambda k: -len("".join(nomes[k]))):
        n = len(nomes[k])
        for i in range(len(ditas) - n + 1) if n else ():
            if textos[i:i + n] == nomes[k] and all(livres[i:i + n]):
                livres[i:i + n] = [False] * n
                inicio[k] = ditas[i]["s"]
                break
    ordem = sorted(t for t in inicio if t is not None)
    return [None if t is None else
            (t, next((x for x in ordem if x > t), max(t + 0.3, fim))) for t in inicio]


def _metricas_util(c, metric):
    """Quadro do boletim útil: sensação (se houver) e chuva com a hora."""
    partes = []
    if c.get("sensacao") is not None:
        partes.append(f'<span>SENSAÇÃO <b>{metric(c, "sensacao", "°")}</b></span>')
    if c.get("prob_chuva") is not None:
        chuva = metric(c, "prob_chuva", "%")
    elif isinstance(c.get("chuva_mm"), (int, float)):
        chuva = "SEM CHUVA" if c["chuva_mm"] < 1 else metric(c, "chuva_mm", " mm", 0)
    else:
        chuva = "—"
    # A voz diz os milímetros: a tela mostra o mesmo número ao lado da chance.
    mm = c.get("chuva_mm")
    if c.get("prob_chuva") is not None and isinstance(mm, (int, float)) and mm >= 2:
        chuva = f'{metric(c, "chuva_mm", " mm", 0)} · {chuva}'
    if c.get("hora_chuva"):
        chuva += " · " + str(c["hora_chuva"]).upper()
    rotulo = "" if chuva == "SEM CHUVA" else "CHUVA "
    partes.append(f'<span>{rotulo}<b>{esc(chuva)}</b></span>')
    if isinstance(c.get("umidade_min"), (int, float)) and c["umidade_min"] <= 30:
        partes.append(f'<span>UMIDADE <b>{c["umidade_min"]}%</b></span>')
    return "".join(partes)


def cena_quadro(p, cena, bat):
    res = bat[cena["batidas"][0]]
    cidades = res["dados"]["cidades"]
    import math
    def metric(c, key, unit, decimals=0):
        v = c.get(key)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            return "—"
        return f"{v:.{decimals}f}".replace(".", ",") + unit
    linhas = []
    falas = horarios_das_cidades(cidades, p.get("palavras") or [], set(cena["batidas"]),
                                 max(bat[i].get("fim", 0) for i in cena["batidas"]))
    # O quadro ocupa toda a altura até a cabeça do apresentador: menos linhas,
    # letra maior; com oito, a última continua acima do cabelo.
    alto = min(118, 696 // max(1, len(cidades)))
    for c, hora in zip(cidades, falas):
        fala = f' data-ini="{hora[0]}" data-fim="{hora[1]}"' if hora else ""
        linhas.append(f'''
  <div class="qd-linha"{fala}>
   <div class="qd-barra"></div>
   <div class="qd-main"><div class="qd-info"><div class="qd-cidade" data-nome="{esc(c["nome"])}">{icone_local(c)} {esc(c["nome"].upper())}</div>
   <div class="qd-metrics">{_metricas_giro(c, metric) if c.get("giro") else _metricas_util(c, metric) if p.get("boletim_util") else (f'<span>CHUVA <b>{metric(c, "prob_chuva", "%")}</b></span><span>VOLUME <b>{metric(c, "chuva_mm", " mm", 1)}</b></span><span>RAJADAS <b>{metric(c, "vento_kmh", " km/h")}</b></span>')}</div></div>
   <div class="qd-cels"><span class="qd-min">{metric(c, "min", "°")}</span><span class="qd-max">{metric(c, "max", "°")}</span></div></div>
  </div>''')
    miolo = f'''{paisagem(p["ceu"], "qd")}
 <div class="qd-veu"></div>
 <div class="qd-topo"><span class="qd-check">✓</span><span class="qd-titulo">{esc(res["dados"].get("titulo", "NA REGIÃO"))}</span></div>
 <div class="qd-cols"><b>MÍN</b><b>MÁX</b></div>
 <div class="qd-painel" style="--h:{alto}px">
  {"".join(linhas)}
 </div>'''
    return _scene(cena, p, NAVY2, miolo)


def cena_alerta(p, cena, bat):
    b = bat[cena["batidas"][0]]
    d = b["dados"]
    if d.get("fonte_painel"):       # aviso oficial para amanhã: o painel do plantão RJ
        import sys
        from plantao_rj.renderizar import CSS_PAINEL, painel_rj
        return _scene(cena, p, RED, f"<style>{CSS_PAINEL}</style>" + painel_rj(d, sys.modules[__name__]))
    tema = tema_visual(b)
    aviso_svg = f'''<svg viewBox="-130 -120 260 230" width="240" height="212"><path d="M0 -105 L118 98 L-118 98 Z" fill="{YEL}" stroke="{PT}" stroke-width="12" stroke-linejoin="round"/>
  <rect x="-13" y="-48" width="26" height="92" rx="10" fill="{PT}"/><circle cx="0" cy="70" r="15" fill="{PT}"/></svg>'''
    miolo = f'''<div class="al-fundo"></div>
 <div class="al-icone">{icone_tempo(tema, 200) if tema != "tempo" else aviso_svg}</div>
 <div class="al-titulo">{esc(d.get("titulo", "ATENÇÃO").upper())}</div>
 <div class="al-det"><span>{esc(d.get("detalhe", ""))}</span></div>
 <div class="al-carimbo" data-layout-allow-overlap="true"><span>ATENÇÃO</span></div>'''
    return _scene(cena, p, RED, miolo)


def _tam_frase(txt):
    n = len(txt)
    return 104 if n <= 40 else 86 if n <= 70 else 70 if n <= 110 else 58


def cena_frase(p, cena, bat):
    blocos = "".join(
        f'<div class="fr-texto" data-b="{i}" style="font-size:{_tam_frase(bat[i]["legenda"])}px">'
        f'{esc(bat[i]["legenda"].upper())}</div>' for i in cena["batidas"])
    miolo = f'''{paisagem(p["ceu"], "f" + cena["id"])}
 <div class="qd-veu"></div>
 {blocos}'''
    return _scene(cena, p, INK, miolo)


def cena_cta(p, cena, bat):
    b = bat[cena["batidas"][0]]
    d = b["dados"]
    chamada = d.get("chamada") or b["legenda"].split(".")[0].strip().upper()
    miolo = f'''<div class="cta-fundo"></div>
 <div class="cta-bloco" id="cta-b1">
  <div class="cta-mascote">{nuvem_rj_svg(230)}</div>
  <div class="cta-chamada" style="font-size:{100 if len(chamada) <= 26 else 82}px">{esc(chamada)}</div>
  <div class="cta-sub">{esc(d.get("sub", "Previsão todo dia às 6h e às 18h"))}</div>
 </div>'''
    return _scene(cena, p, TEAL, miolo)


FAB = {"abertura": cena_abertura, "numero": cena_numero, "quadro": cena_quadro,
       "alerta": cena_alerta, "frase": cena_frase, "cta": cena_cta}


# ------------------------------------------------------------ overlay ---
def ticker(p):
    itens = " &#9679; ".join(
        f'{esc(c["nome"].upper())} <b>{round(c["min"])}°/{round(c["max"])}°</b>' for c in p["cidades"])
    itens += " &#9679; @PREVISAORJ"
    return (f'<div class="tk-faixa"><div class="tk-rot">RIO</div><div class="tk-janela">'
            f'<div id="tk-trilho">{itens} &#9679; {itens}</div></div></div>')


def legenda_html(p):
    """Páginas de até 4 palavras por batida. O quadro das cinco regiões já
    mostra tudo que é falado nele, então ali a legenda sai de cena."""
    paginas = []
    for bi, b in enumerate(p["batidas"]):
        if b["tipo"] == "resumo":
            continue
        pag = []
        for w in (w for w in p["palavras"] if w["b"] == bi):
            pag.append(w)
            if len(pag) == 4 or w["w"][-1] in ".!?":
                paginas.append(pag)
                pag = []
        if pag:
            paginas.append(pag)
    out = []
    for k, pg in enumerate(paginas):
        palavras = "".join(
            f'<span class="lg-w" data-s="{w["s"]}" data-e="{w["e"]}"><span class="lg-bg"></span>'
            f'<span class="lg-t">{esc(w["w"].upper())}</span></span>' for w in pg)
        out.append(f'<div class="lg-pag" id="lg-p{k}" data-s="{pg[0]["s"]}" data-e="{pg[-1]["e"]}">{palavras}</div>')
    return "".join(out)


# ------------------------------------------------------------- página ---
def compor(p):
    dur = p["dur"]
    bat = p["batidas"]
    cenas = p["cenas"]
    ap = APRESENTADOR[p["personagem"]]
    y, m, d = p["data"].split("-")
    data_curta = f'{p["data_ext"].split(",")[0][:3]} {d}/{m}'
    cenas_html = "".join(FAB[c["tipo"]](p, c, bat) for c in cenas)
    ultima = cenas[-1]
    if ultima["tipo"] == "cta":
        t_siga = min(ultima["ini"] + 0.9, dur - 2.2)
    else:
        t_siga = dur - 2.6
    t_siga = round(max(0.5, t_siga), 2)
    dur_follow = round(dur - t_siga, 2)

    dados_js = json.dumps({
        "dur": dur,
        "cenas": [{"id": c["id"], "tipo": c["tipo"], "ini": c["ini"],
                   "fim": (cenas[k + 1]["ini"] if k + 1 < len(cenas) else dur),
                   "batidas": [{"i": i, "ini": bat[i]["ini"], "fim": bat[i]["fim"]} for i in c["batidas"]]}
                  for k, c in enumerate(cenas)],
        "batidas": [{"tipo": b["tipo"], "ini": b["ini"], "fim": b["fim"]} for b in bat],
        "direcao": p.get("direcao", []),
        "bracoD": BRACO_D_POSES,
        "boca": [[t, MOUTH.get(v, 0.3)] for t, v in p["boca"]],
        "palavras": [[w["s"], w["e"], w["w"]] for w in p["palavras"]],
        "tSiga": t_siga,
    }, ensure_ascii=False)
    transicoes = [{"time": c, "shader": s, "duration": 0.45}
                  for c, s in zip(p["cortes"], p["transicoes"])]

    return f'''<!doctype html>
<html lang="pt-BR" data-resolution="portrait">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1080, height=1920" />
<title>{esc(ap["nome"].title())} — Previsão RJ — HyperFrames</title>
<script src="assets/vendor/gsap.min.js"></script>
<style>
@font-face {{ font-family: "BarlowC"; src: url("assets/fonts/BarlowCondensed-ExtraBold.woff2") format("woff2"); font-weight: 800; }}
@font-face {{ font-family: "BarlowCB"; src: url("assets/fonts/BarlowCondensed-Bold.woff2") format("woff2"); font-weight: 700; }}
@font-face {{ font-family: "Poppins"; src: url("assets/fonts/Poppins-Regular.ttf") format("truetype"); font-weight: 400; }}
@font-face {{ font-family: "Poppins"; src: url("assets/fonts/Poppins-Bold.ttf") format("truetype"); font-weight: 700; }}
@font-face {{ font-family: "Poppins"; src: url("assets/fonts/Poppins-ExtraBold.ttf") format("truetype"); font-weight: 800; }}
@font-face {{ font-family: "Poppins"; src: url("assets/fonts/Poppins-Black.ttf") format("truetype"); font-weight: 900; }}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: {NAVY2}; }}
#root {{ position: relative; width: 100%; height: 100%; overflow: hidden; font-family: "Poppins", sans-serif; color: #ffffff; }}
#palco {{ position: absolute; inset: 0; overflow: hidden; }}
.scene {{ position: absolute; inset: 0; overflow: hidden; }}
.paisagem {{ position: absolute; inset: 0; }}
/* ---------- abertura ---------- */
.ab-kicker {{ position: absolute; top: 262px; left: 0; right: 0; display: flex; justify-content: center; gap: 18px; }}
.tag {{ display: block; font-family: "BarlowC", sans-serif; font-size: 50px; letter-spacing: 2px; padding: 6px 22px 4px; border: 5px solid {PT}; }}
.tag-red {{ background-color: {RED}; color: #ffffff; }}
.tag-yel {{ background-color: {YEL}; color: {PT}; }}
.ab-placa {{ position: absolute; top: 360px; left: 70px; right: 70px; height: 470px; background-color: rgba(18,46,67,0.86); border: 6px solid {PT}; border-radius: 36px; box-shadow: 0 14px 0 {PT}; }}
.ab-titulo {{ position: absolute; top: 388px; left: 104px; right: 104px; height: 320px; display: flex; align-items: center; justify-content: center; text-align: center; font-family: "BarlowC", sans-serif; font-size: 104px; line-height: 1.02; color: #ffffff; text-shadow: 0 6px 0 {PT}; }}
.ab-texto {{ width: 100%; overflow-wrap: anywhere; }}
.ab-w {{ display: inline; }}
.ab-w:last-child {{ color: {YEL}; }}
.ab-mascote {{ position: absolute; top: 730px; left: 502px; width: 76px; height: 76px; display: flex; justify-content: center; }}
/* ---------- número ---------- */
.nu-veu {{ position: absolute; inset: 0; background-color: rgba(11,26,40,0.55); }}
.nu-icone {{ position: absolute; top: 255px; left: 0; right: 0; display: flex; justify-content: center; }}
.nu-rot {{ position: absolute; top: 505px; left: 40px; right: 40px; text-align: center; font-family: "BarlowCB", sans-serif; font-size: 54px; letter-spacing: 4px; color: {YEL}; text-shadow: 0 4px 0 {PT}; }}
.nu-val {{ position: absolute; top: 545px; left: 0; right: 0; text-align: center; font-family: "BarlowC", sans-serif; font-size: 230px; line-height: 1; color: #ffffff; text-shadow: 0 12px 0 {PT}, 8px 8px 0 {PT}; }}
.nu-suf {{ font-size: 150px; margin-left: 6px; }}
.nu-carimbo {{ position: absolute; top: 790px; left: 40px; right: 40px; display: flex; justify-content: center; }}
.nu-carimbo span {{ display: block; font-family: "BarlowC", sans-serif; font-size: 62px; color: #ffffff; background-color: {TEAL}; padding: 6px 30px 2px; border: 7px solid {PT}; border-radius: 14px; box-shadow: 0 10px 0 {PT}; white-space: nowrap; }}
/* ---------- quadro (split-flap) ---------- */
.qd-veu {{ position: absolute; inset: 0; background-color: rgba(11,26,40,0.72); }}
.qd-topo {{ position: absolute; top: 240px; left: 56px; display: flex; align-items: center; gap: 16px; }}
.qd-check {{ display: flex; align-items: center; justify-content: center; width: 58px; height: 58px; border-radius: 30px; background-color: {TEAL}; border: 4px solid {PT}; font-size: 36px; font-weight: 900; color: #ffffff; }}
.qd-titulo {{ font-family: "BarlowC", sans-serif; font-size: 62px; color: #ffffff; text-shadow: 0 5px 0 {PT}; }}
.qd-cols {{ position: absolute; top: 264px; right: 66px; display: flex; font-family: "BarlowCB", sans-serif; font-size: 34px; color: {YEL}; letter-spacing: 2px; }}
.qd-cols b {{ width: 124px; text-align: center; font-weight: 700; }}
.qd-painel {{ position: absolute; top: 312px; left: 40px; right: 40px; background-color: #0e1d2c; border: 6px solid {PT}; border-radius: 22px; box-shadow: 0 8px 0 {PT}; }}
.qd-linha {{ position: relative; height: var(--h); padding: 0 20px 0 26px; box-sizing: border-box; border-top: 2px solid #22364a; border-radius: 14px; }}
.qd-linha:first-child {{ border-top-color: transparent; }}
.qd-barra {{ position:absolute;left:4px;top:calc(var(--h)*.16);width:8px;height:calc(var(--h)*.66);background:{YEL};border-radius:5px; }}
.qd-main {{ display:flex;align-items:center;justify-content:space-between;height:100%; }}
.qd-info {{ flex:1;min-width:0; }}
.qd-cidade {{ font-family:"BarlowC",sans-serif;font-size:calc(var(--h)*.5);line-height:1.02;color:white;white-space:nowrap; }}
.qd-cels {{ display:flex;align-items:baseline;font-family:"BarlowC",sans-serif;line-height:1; }}
.qd-cels span {{ width:124px;text-align:center; }}
.qd-min {{ color:#9fd8ff;font-size:calc(var(--h)*.56); }}
.qd-max {{ color:{YEL};font-size:calc(var(--h)*.76); }}
.qd-metrics {{ display:flex;gap:24px;font-family:"BarlowCB",sans-serif;font-size:calc(var(--h)*.39);line-height:1.08;color:#c6d7e5;white-space:nowrap; }}
.qd-metrics b {{ color:white;font-weight:700; }}
/* cidade sendo falada: faixa amarela com texto escuro, legível sem som */
.qd-linha.qd-falada {{ background-color:{YEL};border-color:{YEL};z-index:2; }}
.qd-falada .qd-barra {{ background:{RED}; }}
.qd-falada .qd-cidade, .qd-falada .qd-cels span, .qd-falada .qd-metrics, .qd-falada .qd-metrics b {{ color:{PT}; }}
.qd-dicas {{ font-family:"BarlowCB",sans-serif;font-size:26px;color:{YEL};margin-top:12px;text-align:center;line-height:1.25; }}
/* ---------- alerta ---------- */
.al-fundo {{ position: absolute; inset: 0; background-color: {RED}; background-image: repeating-linear-gradient(135deg, rgba(0,0,0,0.18) 0 44px, rgba(0,0,0,0) 44px 88px); }}
.al-icone {{ position: absolute; top: 250px; left: 0; right: 0; display: flex; justify-content: center; }}
.al-titulo {{ position: absolute; top: 470px; left: 50px; right: 50px; text-align: center; font-family: "BarlowC", sans-serif; font-size: 136px; line-height: 1; color: #ffffff; text-shadow: 0 10px 0 {PT}; }}
.al-det {{ position: absolute; top: 625px; left: 40px; right: 40px; display: flex; justify-content: center; }}
.al-det span {{ display: block; font-family: "BarlowCB", sans-serif; font-size: 56px; color: {PT}; background-color: #ffffff; border: 6px solid {PT}; border-radius: 16px; padding: 4px 26px 0; text-align: center; }}
.al-carimbo {{ position: absolute; top: 770px; left: 0; right: 0; display: flex; justify-content: center; }}
.al-carimbo span {{ display: block; font-family: "BarlowC", sans-serif; font-size: 70px; color: {PT}; background-color: {YEL}; padding: 4px 34px 0; border: 7px solid {PT}; border-radius: 14px; box-shadow: 0 10px 0 {PT}; }}
/* ---------- frase ---------- */
.fr-texto {{ position: absolute; top: 300px; left: 70px; right: 70px; height: 560px; display: flex; align-items: center; justify-content: center; text-align: center; font-family: "BarlowC", sans-serif; line-height: 1.05; color: #ffffff; text-shadow: 0 8px 0 {PT}; opacity: 0; }}
/* ---------- cta ---------- */
.cta-fundo {{ position: absolute; inset: 0; background-color: {TEAL}; background-image: repeating-linear-gradient(135deg, rgba(0,0,0,0.14) 0 40px, rgba(0,0,0,0) 40px 80px); }}
.cta-bloco {{ position: absolute; top: 250px; left: 60px; right: 60px; display: flex; flex-direction: column; align-items: center; }}
.cta-chamada {{ margin-top: 6px; font-family: "BarlowC", sans-serif; line-height: 1; text-align: center; color: #ffffff; text-shadow: 0 8px 0 {PT}; }}
.cta-sub {{ margin-top: 18px; font-size: 40px; font-weight: 800; text-align: center; color: {YEL}; text-shadow: 0 3px 0 {PT}; }}
/* ---------- overlay fixo ---------- */
#hud {{ position: absolute; top: 150px; left: 36px; right: 36px; height: 84px; display: flex; align-items: center; gap: 16px; z-index: 300; }}
.hud-vivo {{ display: flex; align-items: center; gap: 12px; background-color: {RED}; border: 5px solid {PT}; border-radius: 12px; padding: 4px 18px 2px; font-family: "BarlowC", sans-serif; font-size: 44px; color: #ffffff; }}
.hud-ponto {{ width: 20px; height: 20px; border-radius: 10px; background-color: #ffffff; }}
.hud-nome {{ flex: 1; font-family: "BarlowC", sans-serif; font-size: 42px; color: #ffffff; background-color: {INK}; border: 5px solid {PT}; border-radius: 12px; padding: 4px 18px 2px; white-space: nowrap; }}
.hud-rel {{ font-family: "BarlowC", sans-serif; font-size: 44px; color: {PT}; background-color: {YEL}; border: 5px solid {PT}; border-radius: 12px; padding: 4px 16px 2px; }}
#ap-wrap {{ position: absolute; left: -10px; top: 1010px; width: 520px; height: 700px; z-index: 310; }}
#bancada {{ position: absolute; left: 0; right: 0; top: 1520px; bottom: 0; z-index: 320; background-color: {INK}; border-top: 8px solid {PT}; }}
.bc-faixa {{ position: absolute; top: 0; left: 0; right: 0; height: 18px; background-color: {TEAL}; }}
.tk-faixa {{ position: absolute; top: 36px; left: 0; right: 0; height: 78px; display: flex; background-color: #ffffff; border-top: 5px solid {PT}; border-bottom: 5px solid {PT}; }}
.tk-rot {{ flex: 0 0 auto; display: flex; align-items: center; padding: 0 22px; background-color: {RED}; color: #ffffff; font-family: "BarlowC", sans-serif; font-size: 42px; border-right: 5px solid {PT}; }}
.tk-janela {{ position: relative; flex: 1; overflow: hidden; }}
#tk-trilho {{ position: absolute; left: 0; top: 0; width: max-content; height: 68px; line-height: 70px; white-space: nowrap; font-family: "BarlowCB", sans-serif; font-size: 42px; color: {PT}; }}
#tk-trilho b {{ color: {TEAL}; }}
#lt {{ position: absolute; left: 480px; top: 1330px; z-index: 330; }}
.lt-nome {{ display: block; background-color: #ffffff; color: {PT}; font-family: "BarlowC", sans-serif; font-size: 64px; padding: 4px 20px 0; box-shadow: 10px 10px 0 {TEAL}; white-space: nowrap; }}
.lt-cargo {{ display: block; margin-top: 16px; background-color: {PT}; color: {YEL}; font-family: "BarlowCB", sans-serif; font-size: 32px; padding: 4px 18px 2px; width: fit-content; white-space: nowrap; }}
#legenda {{ position: absolute; left: 40px; right: 40px; top: 890px; height: 150px; z-index: 340; }}
.lg-pag {{ position: absolute; inset: 0; display: flex; flex-wrap: wrap; justify-content: center; align-content: center; gap: 6px 14px; opacity: 0; }}
.lg-w {{ position: relative; display: block; padding: 2px 14px 0; background-color: rgba(11,26,40,0.82); border-radius: 12px; }}
.lg-bg {{ position: absolute; inset: 0; border-radius: 10px; background-color: {TEAL}; border: 4px solid {PT}; transform: scaleX(0); transform-origin: 0% 50%; }}
.lg-t {{ position: relative; display: block; font-family: "Poppins", sans-serif; font-weight: 900; font-size: 58px; line-height: 1.15; color: #ffffff; -webkit-text-stroke: 5px {PT}; paint-order: stroke fill; text-shadow: 0 5px 0 {PT}; }}
#follow-slot {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; z-index: 350; }}
#grao {{ position: absolute; inset: -40px; z-index: 900; pointer-events: none; opacity: 0.07;
  background-image: repeating-radial-gradient(circle at 17% 32%, rgba(255,255,255,0.9) 0 1px, rgba(255,255,255,0) 1px 3px), repeating-radial-gradient(circle at 73% 61%, rgba(0,0,0,0.9) 0 1px, rgba(0,0,0,0) 1px 4px); }}
#vinheta {{ position: absolute; inset: 0; z-index: 910; pointer-events: none; background: radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 55%, rgba(0,0,0,0.42) 100%); }}
#glitch {{ position: absolute; inset: 0; z-index: 915; opacity: 0; pointer-events: none; mix-blend-mode: screen; background-image: repeating-linear-gradient(0deg, rgba(255,0,60,0.55) 0 14px, rgba(0,0,0,0) 14px 46px, rgba(0,220,255,0.5) 46px 58px, rgba(0,0,0,0) 58px 120px); }}
#flash {{ position: absolute; inset: 0; z-index: 920; background-color: #ffffff; opacity: 0; pointer-events: none; }}

</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{dur}" data-width="{W}" data-height="{H}">

 <div id="palco">{cenas_html}</div>

 <div id="hud" class="clip" data-start="0" data-duration="{dur}" data-track-index="2">
  <div class="hud-vivo"><span class="hud-ponto" id="hud-ponto"></span>PREVISÃO</div>
  <div class="hud-nome">PREVISÃO RJ · {esc(data_curta)}</div>
  <div class="hud-rel">{esc(p["hora"])}</div>
 </div>

 <div id="ap-wrap" class="clip" data-start="0" data-duration="{dur}" data-track-index="3"><div id="ap-mov">{apresentador_svg(p["personagem"])}</div></div>

 <div id="bancada" class="clip" data-start="0" data-duration="{dur}" data-track-index="4">
  <div class="bc-faixa"></div>
  {ticker(p)}
 </div>

 <div id="lt" class="clip" data-start="0.5" data-duration="4.2" data-track-index="5">
  <span class="lt-nome" id="lt-nome">{esc(ap["nome"])}</span>
  <span class="lt-cargo" id="lt-cargo">{esc(ap["cargo"])}</span>
 </div>

 <div id="legenda" class="clip" data-start="0" data-duration="{dur}" data-track-index="6">{legenda_html(p)}</div>


 <div id="grao" class="clip" data-start="0" data-duration="{dur}" data-track-index="8"></div>
 <div id="vinheta" class="clip" data-start="0" data-duration="{dur}" data-track-index="9"></div>
 <div id="flash" class="clip" data-start="0" data-duration="{dur}" data-track-index="10"></div>
 <div id="glitch" class="clip" data-start="0" data-duration="{dur}" data-track-index="11"></div>

 <audio id="aud-voz" src="assets/audio/narracao.wav" data-start="0" data-duration="{dur}" data-track-index="20" data-volume="1"></audio>
 <audio id="aud-trilha" src="assets/audio/trilha.wav" data-start="0" data-duration="{dur}" data-track-index="21" data-volume="0.14"></audio>
 <audio id="aud-whoosh" src="assets/audio/whoosh.wav" data-start="0" data-duration="{dur}" data-track-index="22" data-volume="0.32"></audio>
</div>

<script>
(function () {{
  var D = {dados_js};
  window.__qaScenes = D.cenas;
  var cenaIds = D.cenas.map(function (c) {{ return c.id; }});
  function q(id, sel) {{ return document.querySelector("#" + id + " " + sel); }}
  function qa(id, sel) {{ return document.querySelectorAll("#" + id + " " + sel); }}

  // A abertura reserva áreas independentes para texto e ícone. Medir novamente
  // quando a fonte local estiver pronta, sem cortar ou ocultar palavras.
  function ajustarAberturas() {{
    document.querySelectorAll(".ab-titulo").forEach(function (quadro) {{
      var texto = quadro.querySelector(".ab-texto");
      var tamanho = 104;
      quadro.style.fontSize = tamanho + "px";
      while ((texto.scrollHeight > quadro.clientHeight - 12 || texto.scrollWidth > quadro.clientWidth) && tamanho > 28) {{
        tamanho -= 2;
        quadro.style.fontSize = tamanho + "px";
      }}
    }});
  }}
  ajustarAberturas();
  if (document.fonts) document.fonts.ready.then(ajustarAberturas);

  // 1) TRANSIÇÕES entre cenas — receitas CSS do catálogo de transições do
  //    HyperFrames (glitch · whip pan · flash). CSS em vez de WebGL porque
  //    renderiza igual em qualquer máquina, inclusive no runner sem GPU.
  var tl = gsap.timeline({{ paused: true }});
  var TR = {json.dumps(transicoes)};
  cenaIds.forEach(function (id, k) {{ tl.set("#" + id, {{ opacity: k === 0 ? 1 : 0, x: 0 }}, 0); }});
  TR.forEach(function (t, k) {{
    var A = "#" + cenaIds[k], B = "#" + cenaIds[k + 1], T = t.time, d = t.duration;
    if (t.shader === "glitch") {{
      var passos = [[-40, 6, 0.9], [55, -8, 0.4], [-25, 12, 1], [70, -4, 0.6], [-15, 3, 0.8], [30, -10, 0.5], [0, 0, 0]];
      passos.forEach(function (p, j) {{
        var tt = T + j * d / passos.length;
        tl.set("#palco", {{ x: p[0], skewX: p[1] }}, tt);
        tl.set("#glitch", {{ opacity: p[2], backgroundPositionY: (j * 97 % 300) + "px" }}, tt);
      }});
      tl.set(B, {{ opacity: 1 }}, T + d * 0.45);
      tl.set(A, {{ opacity: 0 }}, T + d * 0.5);
    }} else if (t.shader === "whip-pan") {{
      tl.set(B, {{ opacity: 1 }}, T);
      tl.fromTo(A, {{ x: 0, filter: "blur(0px)" }}, {{ x: -1080, filter: "blur(24px)", duration: d, ease: "power3.in" }}, T);
      tl.fromTo(B, {{ x: 1080, filter: "blur(24px)" }}, {{ x: 0, filter: "blur(0px)", duration: d, ease: "power3.out" }}, T + d * 0.35);
      tl.set(A, {{ opacity: 0 }}, T + d);
    }} else {{
      tl.fromTo("#flash", {{ opacity: 0 }}, {{ opacity: 1, duration: d * 0.45, ease: "power2.in" }}, T);
      tl.set(B, {{ opacity: 1 }}, T + d * 0.45);
      tl.set(A, {{ opacity: 0 }}, T + d * 0.45);
      tl.to("#flash", {{ opacity: 0, duration: d * 0.55, ease: "power2.out" }}, T + d * 0.45);
    }}
  }});

  function shake(alvo, t0, f) {{
    [[6, -5], [-5, 4], [3, -2], [0, 0]].forEach(function (s, k) {{
      tl.set(alvo, {{ x: s[0] * f, y: s[1] * f }}, t0 + k / 30);
    }});
  }}

  D.cenas.forEach(function (c) {{
    var id = c.id;
    // 2) ABERTURA — headline-slam do título, palavra por palavra
    if (c.tipo === "abertura") {{
      // Informação e ícone visíveis no primeiro quadro, sem vinheta.
      tl.set(qa(id, ".tag, .ab-w, .ab-placa, .ab-mascote"), {{ opacity: 1, scale: 1 }}, c.ini);
    }}
    // 3) NÚMERO — count-up + headline-slam + camera-shake + carimbo do lugar
    if (c.tipo === "numero") {{
      var dig = q(id, ".nu-dig");
      tl.set(dig, {{ textContent: dig.getAttribute("data-alvo") }}, c.ini);
      var raios = q(id, ".nu-raios");
      if (raios) tl.fromTo(raios, {{ rotation: 0, svgOrigin: "0 0" }}, {{ rotation: 60, duration: c.fim - c.ini, ease: "none" }}, c.ini);
      var gotas = q(id, ".nu-gotas");
      if (gotas) tl.fromTo(gotas, {{ y: -10 }}, {{ y: 14, duration: 0.25, repeat: Math.max(1, Math.floor((c.fim - c.ini) / 0.25)), yoyo: true, ease: "sine.inOut" }}, c.ini);
      var car = q(id, ".nu-carimbo");
      if (car) {{
        tl.set(car.querySelector("span"), {{ opacity: 1 }}, c.ini);
      }}
    }}
    // 4) QUADRO — split-flap (Solari) das cinco regiões + destaque da falada
    if (c.tipo === "quadro") {{
      tl.fromTo(q(id, ".qd-topo"), {{ scale: 0.6, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.4, ease: "back.out(2.2)" }}, c.ini + 0.05);
      tl.fromTo(q(id, ".qd-painel"), {{ y: 120, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }}, c.ini + 0.15);
      tl.fromTo(qa(id, ".qd-linha"), {{ x: -60, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.3, stagger: 0.1, ease: "power2.out" }}, c.ini + 0.3);
      var seq = "0123456789";
      qa(id, ".flap").forEach(function (f, k) {{
        var alvoF = f.getAttribute("data-alvo"), fim = seq.indexOf(alvoF), t0 = c.ini + 0.45 + k * 0.04;
        if (fim >= 0) for (var j = 0; j < 7; j++) tl.set(f, {{ textContent: seq[(fim + 3 + j) % 10] }}, t0 + j * 0.045);
        tl.set(f, {{ textContent: alvoF }}, t0 + 7 * 0.045);
        tl.fromTo(f, {{ scaleY: 0.2 }}, {{ scaleY: 1, duration: 0.32, ease: "bounce.out" }}, t0);
      }});
      // Cidade falada fica acesa até a próxima. Horários prontos do Python.
      qa(id, ".qd-linha[data-ini]").forEach(function (ln) {{
        var t0 = parseFloat(ln.getAttribute("data-ini")), t1 = parseFloat(ln.getAttribute("data-fim"));
        tl.set(ln, {{ attr: {{ "class": "qd-linha qd-falada" }} }}, t0);
        tl.set(ln, {{ attr: {{ "class": "qd-linha" }} }}, t1);
        tl.fromTo(ln, {{ scale: 1 }}, {{ scale: 1.03, duration: 0.18, ease: "back.out(3)", immediateRender: false }}, Math.max(t0, c.ini + 0.7));
        tl.to(ln, {{ scale: 1, duration: 0.12 }}, Math.max(c.ini + 0.9, t1 - 0.12));
      }});
    }}
    // 5) ALERTA — triângulo pulsando, título batendo, carimbo ATENÇÃO
    if (c.tipo === "alerta") {{
      tl.fromTo(q(id, ".al-icone"), {{ scale: 0.2, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.4, ease: "back.out(2.5)" }}, c.ini + 0.02);
      tl.fromTo(q(id, ".al-icone"), {{ scale: 1 }}, {{ scale: 1.08, duration: 0.3, repeat: Math.max(1, Math.floor((c.fim - c.ini) / 0.3)), yoyo: true, ease: "sine.inOut", immediateRender: false }}, c.ini + 0.45);
      tl.fromTo(q(id, ".al-titulo"), {{ scale: 2.2, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.35, ease: "power4.in" }}, c.ini + 0.12);
      shake(q(id, ".al-titulo"), c.ini + 0.47, 4);
      tl.fromTo(q(id, ".al-det"), {{ y: 40, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.3, ease: "power3.out" }}, c.ini + 0.5);
      var tA = c.ini + Math.min(1.2, (c.fim - c.ini) * 0.4);
      tl.fromTo(q(id, ".al-carimbo span"), {{ scale: 3, rotation: 16, opacity: 0 }}, {{ scale: 1, rotation: -6, opacity: 1, duration: 0.28, ease: "power4.in" }}, tA);
      shake(q(id, ".al-carimbo"), tA + 0.28, 3);
    }}
    // 6) FRASE — cada fala entra e sai no tempo dela
    if (c.tipo === "frase") {{
      c.batidas.forEach(function (b, k) {{
        var el = q(id, '.fr-texto[data-b="' + b.i + '"]');
        var sai = k + 1 < c.batidas.length ? c.batidas[k + 1].ini : c.fim;
        tl.fromTo(el, {{ opacity: 0, y: 60, scale: 0.9 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.35, ease: "back.out(1.8)" }}, b.ini + 0.02);
        if (k + 1 < c.batidas.length) tl.to(el, {{ opacity: 0, y: -40, duration: 0.2 }}, sai - 0.15);
      }});
    }}
    // 7) CTA — mascote, chamada e o card "Seguir" (sub-composição)
    if (c.tipo === "cta") {{
      tl.fromTo(q(id, ".cta-mascote"), {{ y: -300, rotation: 20 }}, {{ y: 0, rotation: 0, duration: 0.55, ease: "bounce.out" }}, c.ini + 0.02);
      tl.fromTo(q(id, ".cta-chamada"), {{ scale: 0.5, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.35, ease: "back.out(2.4)" }}, c.ini + 0.12);
      tl.fromTo(q(id, ".cta-sub"), {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.3 }}, c.ini + 0.35);
      tl.to("#cta-b1", {{ y: -30, scale: 0.9, duration: 0.4, ease: "power2.inOut" }}, D.tSiga - 0.1);
    }}
  }});
  tl.to("#vinheta", {{ opacity: 1.0, duration: 0.3 }}, D.dur - 0.35);

  // 8) HUD: ponto do AO VIVO piscando (repeat finito), ticker correndo
  var nPisca = Math.floor(D.dur / 0.9);
  tl.fromTo("#hud-ponto", {{ opacity: 1 }}, {{ opacity: 0.15, duration: 0.45, repeat: nPisca * 2 - 1, yoyo: true, ease: "steps(1)" }}, 0);
  tl.fromTo("#hud", {{ y: -140 }}, {{ y: 0, duration: 0.4, ease: "back.out(1.6)" }}, 0);
  var trilho = document.getElementById("tk-trilho");
  // Rodapé: 30 px/s (1 pixel por quadro a 30 fps), transform x sem reflow.
  var tickerMaxPxPorSegundo = 30;
  var tickerDistancia = Math.floor(Math.min(trilho.scrollWidth / 2, tickerMaxPxPorSegundo * D.dur));
  if (tickerDistancia > 0) {{
    tl.fromTo(trilho, {{ x: 0 }}, {{ x: -tickerDistancia, duration: tickerDistancia / tickerMaxPxPorSegundo, ease: "none", force3D: false }}, 0);
  }}

  // 9) LOWER THIRD — entra e sai
  tl.fromTo("#lt-nome", {{ xPercent: -120, opacity: 0 }}, {{ xPercent: 0, opacity: 1, duration: 0.35, ease: "power3.out" }}, 0.5);
  tl.fromTo("#lt-cargo", {{ xPercent: -120, opacity: 0 }}, {{ xPercent: 0, opacity: 1, duration: 0.35, ease: "power3.out" }}, 0.62);
  tl.to(["#lt-nome", "#lt-cargo"], {{ xPercent: 130, opacity: 0, duration: 0.3, ease: "power2.in", stagger: 0.06 }}, 4.3);

  // 10) APRESENTADOR — respiração, piscadas, sobrancelhas, aponta pro telão
  var svg = document.getElementById("ap-svg");
  var ombroE = svg.getAttribute("data-ombro-e");
  // Cada pose usa os mesmos pontos SVG; o GSAP interpola somente coordenadas.
  // Easing monotônico evita que mão e cotovelo ultrapassem a zona segura.
  function posarBracoD(nome, t, duracao) {{
    var p = D.bracoD[nome];
    var caminho = "M353 428 L" + p[0] + " " + p[1] + " L" + p[2] + " " + p[3];
    var dedo = "M" + p[2] + " " + p[3] + " L" + p[4] + " " + p[5];
    tl.to(".ap-segmentoD", {{attr:{{d:caminho}}, duration:duracao, ease:"sine.inOut"}}, t);
    tl.to("#ap-maoD", {{attr:{{cx:p[2],cy:p[3]}}, duration:duracao, ease:"sine.inOut"}}, t);
    tl.to(".ap-indicadorD", {{attr:{{d:dedo}}, duration:duracao, ease:"sine.inOut"}}, t);
    tl.to("#ap-dedo", {{opacity:nome === "repouso" ? 0 : 1, duration:duracao, ease:"sine.inOut"}}, t);
  }}
  tl.fromTo("#ap-wrap", {{ y: 700 }}, {{ y: 0, duration: 0.5, ease: "back.out(1.4)" }}, 0);
  var nResp = Math.max(1, Math.floor(D.dur / 1.6));
  tl.fromTo("#ap-corpo", {{ scaleY: 1, svgOrigin: "260 640" }}, {{ scaleY: 1.018, duration: 0.8, repeat: nResp * 2 - 1, yoyo: true, ease: "sine.inOut" }}, 0);
  tl.fromTo("#ap-cabeca", {{ y: 0 }}, {{ y: -5, duration: 0.8, repeat: nResp * 2 - 1, yoyo: true, ease: "sine.inOut" }}, 0);
  for (var tp = 1.3; tp < D.dur - 0.3; tp += 2.9) {{
    tl.set("#ap-palp", {{ opacity: 1 }}, tp);
    tl.set("#ap-palp", {{ opacity: 0 }}, tp + 0.1);
  }}
  D.batidas.forEach(function (b, k) {{
    tl.fromTo(["#ap-sobE", "#ap-sobD"], {{ y: 0 }}, {{ y: -14, duration: 0.12, yoyo: true, repeat: 1, ease: "power2.out" }}, b.ini);
    tl.fromTo("#ap-mov", {{ rotation: 0, svgOrigin: "260 640" }}, {{ rotation: (k % 2 ? .6 : -.6), duration: 0.18, yoyo: true, repeat: 1, ease: "power1.inOut" }}, b.ini);
    var d = D.direcao[k];
    if (d) {{
      // O braço E está livre; o braço D continua apontando para o telão.
      var graus = {{ repouso:0, explicar:-7, apontar:-12, enfatizar:-10, alertar:-16, acolher:-5, perguntar:-10 }};
      // Para FORA do corpo (positivo no braço esquerdo da tela): o sinal
      // negativo levava a mão para trás do tronco (17/12/2026).
      var angulo = Math.max(0, Math.min(16, Math.abs(graus[d.gesto] || 0) * (Number(d.energia) || 0)));
      var trecho = Math.min(.58, Math.max(.2, (b.fim-b.ini)*.28));
      tl.fromTo("#ap-bracoE", {{rotation:0, svgOrigin:ombroE}},
        {{rotation:angulo, duration:trecho, yoyo:true, repeat:1, ease:"sine.inOut", immediateRender:false}}, b.ini+.04);
      var zoom = {{aproximar:1.06,aproximar_suave:1.035,abrir:1,estabilizar:1,manter:1.015}};
      // Só o avatar é aproximado: números e cartões nunca sofrem zoom.
      tl.to("#ap-wrap", {{scale:b.tipo === "resumo" ? 1 : (zoom[d.camera]||1), duration:.42, ease:"power2.inOut"}}, b.ini);
    }}
  }});
  if (D.direcao.length) tl.to("#ap-wrap", {{scale:1,duration:.22,ease:"power2.out"}},Math.max(0,D.dur-.27));
  D.cenas.forEach(function (c) {{
    var dado = (c.tipo === "numero" || c.tipo === "alerta");
    tl.to("#ap-pupilas", {{ x: dado ? 8 : 0, y: dado ? -7 : 0, duration: 0.2 }}, c.ini + 0.1);
    if (dado) {{
      // Aponta sem rodar o braço através do pescoço; repouso antes da próxima cena.
      var janelaD = c.fim - c.ini;
      if (janelaD >= 0.7) {{
        posarBracoD("alto", c.ini + 0.1, 0.3);
        posarBracoD("repouso", c.fim - 0.3, 0.3);
      }}
    }}
    if (c.tipo === "quadro") {{
      // Gestos do piloto do canal do Sul Fluminense: o dedo aponta cada cidade do
      // quadro, o braço acompanha a altura da linha e o olhar segue o dedo.
      // Posições pelo layout (offset*), imunes aos transforms de entrada.
      var painel = q(c.id, ".qd-painel"), lins = qa(c.id, ".qd-linha");
      if (painel && lins.length) {{
        var normQ = function (s) {{ return s.toUpperCase().replace(/[^A-ZÁÉÍÓÚÂÊÔÃÕÇ]/g, ""); }};
        var alvos = [];
        lins.forEach(function (ln, k) {{
          var cid = ln.querySelector(".qd-cidade");
          var nome = "";
          if (cid) cid.textContent.split(" ").some(function (tk) {{ var n = normQ(tk); if (n.length >= 3) {{ nome = n; return true; }} return false; }});
          var t = null;
          for (var i = 0; nome && i < D.palavras.length; i++) {{
            var w = D.palavras[i];
            if (w[0] >= c.ini && w[0] < c.fim && normQ(w[2]) === nome) {{ t = w[0]; break; }}
          }}
          // Nome completo casado no Python vale mais que a primeira palavra.
          if (qa(c.id, ".qd-linha[data-ini]").length) t = ln.hasAttribute("data-ini") ? parseFloat(ln.getAttribute("data-ini")) : null;
          var x = painel.offsetLeft + ln.offsetLeft + 22 + Math.min(cid ? cid.offsetWidth : 300, 360) / 2;
          var y = painel.offsetTop + ln.offsetTop + ln.offsetHeight / 2;
          alvos.push({{ k: k, t: t, x: x, y: y }});
        }});
        var falados = alvos.filter(function (a) {{ return a.t !== null; }});
        var ini = c.ini + 0.75, fimG = Math.max(ini + 0.5, c.fim - 0.6);
        if (falados.length < 2) {{
          var passo = (fimG - ini) / alvos.length;
          alvos.forEach(function (a, j) {{ a.t = ini + j * passo; }});
        }} else {{
          alvos = falados.sort(function (a, b) {{ return a.t - b.t; }});
        }}
        alvos.forEach(function (a, j) {{
          // Escolhe a altura mais próxima sem sair do corredor lateral seguro.
          var pose = a.y < 620 ? "alto" : (a.y > 800 ? "baixo" : "medio");
          if (a.t + 0.4 <= c.fim - 0.4) posarBracoD(pose, a.t, 0.4);
          tl.to("#ap-pupilas", {{ x: Math.max(-8, Math.min(8, (a.x - 343) / 40)), y: -7, duration: 0.3, ease: "sine.inOut" }}, a.t);
          if (falados.length < 2) {{
            tl.fromTo(lins[a.k], {{ backgroundColor: "rgba(255,209,102,0.30)" }}, {{ backgroundColor: "rgba(255,209,102,0)", duration: 0.9, ease: "power1.out", immediateRender: false }}, a.t);
          }}
        }});
        var volta = Math.max(c.ini, c.fim - 0.4);
        posarBracoD("repouso", volta, Math.min(0.4, c.fim - volta));
        tl.to("#ap-pupilas", {{ x: 0, y: 0, duration: 0.3 }}, volta);
      }}
    }}
  }});

  // 11) LIP SYNC — a boca segue a energia do áudio (amplitude.py)
  D.boca.forEach(function (c) {{
    tl.set("#ap-boca-abre", {{ scaleY: c[1], scaleX: 0.75 + 0.25 * c[1], svgOrigin: "0 0" }}, c[0]);
  }});

  // 12) LEGENDA KARAOKÊ (caption-highlight): página por página, palavra por palavra
  var pags = document.querySelectorAll(".lg-pag");
  pags.forEach(function (pg, k) {{
    var s = parseFloat(pg.getAttribute("data-s")), e = parseFloat(pg.getAttribute("data-e"));
    var prox = k + 1 < pags.length ? parseFloat(pags[k + 1].getAttribute("data-s")) : D.dur;
    var sai = Math.min(prox, e + 0.35);
    tl.fromTo(pg, {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.12, ease: "power2.out" }}, Math.max(0, s - 0.05));
    tl.to(pg, {{ opacity: 0, duration: 0.06 }}, sai - 0.06);
    pg.querySelectorAll(".lg-w").forEach(function (w) {{
      var ws = parseFloat(w.getAttribute("data-s")), we = parseFloat(w.getAttribute("data-e"));
      var bg = w.querySelector(".lg-bg");
      tl.fromTo(bg, {{ scaleX: 0 }}, {{ scaleX: 1, duration: Math.min(0.12, we - ws), ease: "power2.out" }}, ws);
      tl.fromTo(w, {{ scale: 1 }}, {{ scale: 1.08, duration: 0.08, yoyo: true, repeat: 1, ease: "power1.out" }}, ws);
      tl.to(bg, {{ scaleX: 0, transformOrigin: "100% 50%", duration: 0.08 }}, we);
    }});
  }});

  // 13) nuvens, mar, bondinho e chuva do telão (movimento contínuo, finito)
  document.querySelectorAll("[class$='-nuvem']").forEach(function (n) {{
    tl.to(n, {{ x: "+=" + n.getAttribute("data-dx"), duration: D.dur, ease: "none" }}, 0);
  }});
  document.querySelectorAll("[class$='-mar']").forEach(function (m) {{
    tl.fromTo(m, {{ x: 0 }}, {{ x: 60, duration: 1.4, repeat: Math.floor(D.dur / 1.4), ease: "none" }}, 0);
  }});
  document.querySelectorAll("[class$='-bonde']").forEach(function (b) {{
    tl.fromTo(b, {{ x: 0, y: 0 }}, {{ x: -60, y: 57, duration: D.dur, ease: "none" }}, 0);
  }});
  document.querySelectorAll("[class$='-raios']").forEach(function (r) {{
    tl.fromTo(r, {{ rotation: 0, svgOrigin: "0 0" }}, {{ rotation: 40, duration: D.dur, ease: "none" }}, 0);
  }});
  document.querySelectorAll("[class$='-chuva']").forEach(function (c) {{
    tl.fromTo(c, {{ y: -120 }}, {{ y: 0, duration: 0.35, repeat: Math.floor(D.dur / 0.35), ease: "none" }}, 0);
  }});

  // 14) grão de filme com deslocamento em degraus
  for (var gk = 0; gk < D.dur * 12; gk++) {{
    tl.set("#grao", {{ x: ((gk * 37) % 40) - 20, y: ((gk * 53) % 40) - 20 }}, gk / 12);
  }}

  window.__timelines["main"] = tl;
}})();
</script>
</body>
</html>
'''


# ---------------------------------------------- proteção anatômica (rede) ---
# Padrão da rede (17/12/2026): todo HTML sai com o rig_anatomico.js logo
# depois do GSAP — limites de ombro/dedo e anticolisão com cabeça, pescoço e
# tronco em todos os quadros. Ver hyperframes/rig_anatomico.py.
import sys as _sys  # noqa: E402
from pathlib import Path as _Path  # noqa: E402
if str(_Path(__file__).resolve().parent) not in _sys.path:
    _sys.path.insert(0, str(_Path(__file__).resolve().parent))
import rig_anatomico as _rig_anatomico  # noqa: E402

_compor_sem_protecao = compor


def compor(p):  # noqa: F811
    return _rig_anatomico.injetar(_compor_sem_protecao(p))

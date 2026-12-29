"""Cinco formatos com validação de dados antes de produzir a fala."""
from datetime import date, timedelta
from .contrast import regional_contrast
from .cinco import cinco_regioes, fala_resumo
from .engine import evaluate, stamp
from .rodizio import em_risco, ordenar_abertura
from .giro import do_snapshot as giro_do_dia
from .script import (build_script, decimal_br, em_local, em_locais,
                     faixa_escrita, faixa_falada, hora_agora, janela_legivel,
                     number, para_voz, pico_escrito, pico_falado)

TITLES = {'rio_antes_de_sair': 'RIO ANTES DE SAIR', 'chove_onde': 'O TEMPO MUDA ONDE?',
          'vai_dar_praia': 'VAI DAR PRAIA?', 'fim_de_semana': 'SEU FIM DE SEMANA', 'vai_ao_jogo': 'VAI AO JOGO?',
          'amanha_no_rio': 'AMANHÃ NO RIO'}



def abertura_chuva_24h(bloco, quando):
    """Prioridade editorial obrigatória: acumulado previsto no dia local >= 50 mm."""
    from math import isfinite
    locais = list(bloco.get('locations') or [])
    scan = (bloco.get('rain_scan_rs') or {})
    locais.extend(scan.get('pontos') or [])
    if scan.get('ponto'):
        locais.append(scan['ponto'])
    afetados = {}
    for local in locais:
        mm = local.get('rain_mm')
        nome = local.get('name')
        if nome and isinstance(mm, (int, float)) and not isinstance(mm, bool) and isfinite(mm) and mm >= 50:
            afetados[nome] = max(mm, afetados.get(nome, 0))
    if not afetados:
        return None
    ordem = sorted(afetados, key=lambda nome: (-afetados[nome], nome))
    pico = afetados[ordem[0]]
    volume = f'{pico:g}'.replace('.', ',')
    nomes = ', '.join(ordem[:3])
    if len(ordem) > 3:
        nomes += ' e outras localidades'
    fala = (f'Se você mora em {nomes}, preste atenção! '
            f'Grande volume de chuva previsto {quando}: até {volume} milímetros em 24 horas, '
            f'com risco de alagamentos.')
    return batida(fala, 'gancho', numero=f'{volume} mm',
                  sub='GRANDE VOLUME DE CHUVA · 24H', local=ordem[0],
                  destaque_local=True, alerta_chuva_24h=True, localidades=ordem)


def gancho_info(locs, data, quando, *, ancora=None, canal=""):
    """Seleciona fatos por impacto; calendário só varia alternativas igualmente úteis."""
    from datetime import date
    from math import isfinite
    def v(c, *keys):
        return next((c[k] for k in keys if isinstance(c.get(k), (int, float))
                     and not isinstance(c[k], bool) and isfinite(c[k])), None)
    def nome(c):
        return c.get("name") or c.get("nome") or c.get("point")
    def fmt(x):
        return f"{x:g}".replace(".", ",")
    try:
        alvo = date.fromisoformat(str(data)[:10]).toordinal()
        noite = int(quando == "amanhã")
        slot = (alvo - noite) * 2 + noite + sum(map(ord, canal))
    except (TypeError, ValueError):
        slot = 0
    fatos = []
    def add(score, c, texto, numero, tema, sub):
        fatos.append((score, c is ancora, {"fala": texto, "numero": numero,
                      "tema": tema, "sub": sub, "local": nome(c)}))
    for c in locs:
        n = nome(c)
        if not n:
            continue
        mx, mn = v(c, "max_c", "max"), v(c, "min_c", "min")
        mm = v(c, "rain_mm", "chuva_mm")
        prob = v(c, "rain_probability_pct", "rain_pct", "prob_chuva")
        raj = v(c, "wind_gust_max_kmh", "gust_kmh", "wind_gust_kmh", "rajada_kmh")
        um = v(c, "relative_humidity_min", "humidity_min_pct", "relative_humidity_min_pct", "umidade_min")
        # Em SP, volume de chuva comum permanece no final; risco tem prioridade.
        if mm is not None and mm >= 50:
            add(95, c, f"{n}: até {fmt(mm)} milímetros de chuva {quando}.", f"{fmt(mm)} mm", "chuva", "GRANDE VOLUME DE CHUVA")
        if raj is not None and raj >= 60 and canal != "sp":
            add(90, c, f"{n}: rajadas de até {fmt(raj)} quilômetros por hora {quando}.", f"{fmt(raj)} km/h", "vento", "RAJADAS PREVISTAS")
        if mm is not None and 10 < mm < 50 and canal != "sp":
            add(78, c, f"{n}: previsão de {fmt(mm)} milímetros de chuva {quando}.", f"{fmt(mm)} mm", "chuva", "CHUVA PREVISTA")
        if prob is not None and 70 <= prob <= 100 and canal != "sp":
            add(70, c, f"{n}: {fmt(prob)} por cento de chance de chuva {quando}.", f"{fmt(prob)}%", "chuva", "CHANCE DE CHUVA")
        if um is not None and 0 <= um <= 30 and canal != "sp":
            add(80, c, f"{n}: umidade pode cair a {fmt(um)} por cento {quando}.", f"{fmt(um)}%", "umidade", "UMIDADE MÍNIMA")
        if mx is not None and mx >= 35:
            add(75, c, f"{n}: máxima de {round(mx)} graus {quando}.", f"{round(mx)}°", "calor", "CALOR PREVISTO")
        if mn is not None and mn <= 8:
            add(76, c, f"{n}: mínima de {round(mn)} graus {quando}.", f"{round(mn)}°", "frio", "MÍNIMA PREVISTA")
        if mx is not None and mn is not None and mx - mn >= 12:
            lo, hi = round(mn), round(mx)
            faixas = (
                f"{n}: de {lo} a {hi} graus {quando}.",
                f"{n}, espere {lo} a {hi} graus {quando}.",
                f"Planeje {quando}: {n}, de {lo} a {hi} graus.",
                f"{n}, mínima de {lo} e máxima de {hi} graus {quando}.",
                f"{quando.capitalize()}: {n}, entre {lo} e {hi} graus.",
                f"{n}: {hi} graus de máxima {quando}; mínima de {lo}.",
                f"Vai sair em {n}? {lo} a {hi} graus {quando}.",
                f"{n}, faixa de {lo} a {hi} graus {quando}.",
                f"{n}: {lo} graus de mínima, {hi} de máxima {quando}.",
                f"Antes de sair: {n}, {lo} a {hi} graus {quando}.",
                f"{n}, temperatura prevista {quando}: {lo} a {hi} graus.",
                f"{n}: diferença de {hi-lo} graus entre mínima e máxima {quando}.",
                f"Organize {quando}: {n}, {lo} a {hi} graus.",
                f"Confira {n}: de {lo} a {hi} graus {quando}.",
                f"{n}, máxima de {hi} graus e mínima de {lo} {quando}.",
                f"Para {quando}, {n}: {lo} a {hi} graus.",
                f"{n}: temperatura entre {lo} e {hi} graus {quando}.",
                f"{n}, de {lo} graus até {hi} {quando}.",
                f"Em {n}, {quando}: de {lo} a {hi} graus.",
                f"{n}, previsão de {lo} a {hi} graus {quando}.",
            )
            add(65, c, faixas[slot % len(faixas)], f"{hi}°", "temperatura", "MÁXIMA PREVISTA")
        if mx is not None:
            hi = round(mx)
            frases = (
                f"{n}: máxima de {hi} graus {quando}.",
                f"{n}, prepare-se para {hi} graus {quando}.",
                f"Vai sair em {n}? Máxima de {hi} graus {quando}.",
                f"{n}: até {hi} graus {quando}.",
                f"Planeje {quando}: {n}, máxima de {hi} graus.",
                f"{quando.capitalize()}, {n} pode chegar a {hi} graus.",
                f"{n}, previsão de até {hi} graus {quando}.",
                f"Antes de sair: {n}, {hi} graus de máxima {quando}.",
                f"{n}: a máxima chega a {hi} graus {quando}.",
                f"Quanto faz em {n} {quando}? Até {hi} graus.",
                f"{n}, máxima prevista {quando}: {hi} graus.",
                f"Em {n}, {quando}, máxima de {hi} graus.",
                f"{n}: prepare o dia para até {hi} graus {quando}.",
                f"Confira {n}: {hi} graus de máxima {quando}.",
                f"{n}, o termômetro pode chegar a {hi} graus {quando}.",
                f"{n}: temperatura máxima prevista de {hi} graus {quando}.",
                f"Para {quando}, {n}: máxima de {hi} graus.",
                f"{n}, até {hi} graus na previsão de {quando}.",
                f"{n}: o dia pode chegar a {hi} graus {quando}.",
                f"Organize {quando}: {n}, até {hi} graus.",
            )
            add(40, c, frases[slot % len(frases)], f"{round(mx)}°", "temperatura", "MÁXIMA PREVISTA")
    if not fatos:
        return {"fala": f"Confira a previsão {quando}.", "tema": "tempo", "numero": "", "sub": "", "local": ""}
    melhor = max(f[0] for f in fatos)
    empatados = [f for f in fatos if f[0] == melhor]
    preferidos = [f for f in empatados if f[1]]
    escolhido = (preferidos or empatados)[(slot // 3) % len(preferidos or empatados)][2]
    return escolhido


def gancho_manha(snapshot):
    """Uma abertura factual compartilhada por voz, tela e legenda.

    Risco em qualquer região vence a preferência de audiência. Em condições
    equivalentes, capital/metrópole abrem; o giro mantém todos os seus lugares.
    """
    from .cinco import relevancia
    from .rodizio import ORDEM
    bloco = snapshot['forecast']['today']
    locais = list({l['id']: l for l in [*(bloco.get('locations') or []),
                                       *(bloco.get('giro') or [])] if l.get('id')}.values())
    validos = [l for l in locais if number(l.get('max_c')) and not isinstance(l['max_c'], bool)]
    if not validos:
        raise ValueError('Abertura da manhã sem temperatura verificável')
    nivel = max(map(relevancia, validos))
    riscos = [l for l in locais if (number(l.get('rain_mm')) and l['rain_mm'] >= 50)
              or (number(l.get('wind_gust_max_kmh')) and l['wind_gust_max_kmh'] >= 60)]
    candidatos = riscos or [l for l in validos if relevancia(l) == nivel]
    metro_ids = set(ORDEM) - {'cabo_frio', 'marica', 'araruama', 'saquarema',
        'arraial_do_cabo', 'rio_das_ostras', 'sao_pedro_da_aldeia',
        'armacao_dos_buzios', 'iguaba_grande', 'casimiro_de_abreu'}
    metro_zonas = {'centro', 'zona_sul', 'zona_norte', 'zona_oeste', 'baixada',
                    'niteroi_baia', 'niteroi_oceanica', 'capital', 'baixada_grande_rio'}
    preferidos = [l for l in candidatos if l.get('id') in metro_ids
                  or l.get('zone') in metro_zonas]
    info = gancho_info(candidatos if riscos else (preferidos or candidatos), bloco.get('date'), 'hoje', canal='previsao-rj')
    local = next((l for l in candidatos if l.get('name') == info['local']), None)
    leitura = janela_legivel((local or {}).get('rain_window'), hora_agora())
    if info['tema'] == 'chuva' and nivel < 3 and leitura:
        if leitura['tipo'] == 'faixa':
            fala = f"{local['name']}: chuva mais provável hoje " + faixa_falada(leitura['inicio'], leitura['fim']) + '.'
            legenda = f"{local['name']}: chuva mais provável hoje " + faixa_escrita(leitura['inicio'], leitura['fim']) + '.'
        else:
            fala = f"{local['name']}: maior chance de chuva hoje " + pico_falado(leitura['hora']) + '.'
            legenda = f"{local['name']}: maior chance de chuva hoje " + pico_escrito(leitura['hora']) + '.'
        info['fala'] = fala
    else:
        legenda = info['fala']
    fala = info.pop('fala')
    return batida(fala, 'gancho', legenda=legenda, **info, destaque_local=True)


def gancho_rotativo(locs, data, quando, *, ancora=None, canal=""):
    return gancho_info(locs, data, quando, ancora=ancora, canal=canal)["fala"]


CTA_PREVISAO = "Qual é a sua cidade ou bairro? Digite nos comentários para receber a previsão. Siga nosso perfil e compartilhe."


def engajamento_rotativo(data, quando, local="", canal=""):
    """Encerramento fixo do Previsão RJ, em qualquer turno."""
    return CTA_PREVISAO


def batida(fala, tipo='nenhum', legenda=None, **dados):
    """`legenda` só difere da fala quando a tela pede forma curta ("23h")
    e a voz pede extenso ("vinte e três horas")."""
    return {'fala': para_voz(fala), 'legenda': decimal_br(legenda or fala),
            'tipo': tipo, 'dados': dados}



def destaque_da_semana(snapshot, locations):
    """Destaques por DIA DE PUBLICAÇÃO, nunca pela data de amanhã.

    São Gonçalo: segundas e quintas (segunda oportunidade na semana).
    Icaraí, Niterói: terças e sábados. Se a coleta não trouxer mínima e
    máxima válidas, não cita uma previsão sem dados.
    """
    try:
        dia = date.fromisoformat(snapshot['forecast']['today']['date']).weekday()
    except (KeyError, ValueError, TypeError):
        return None
    local_id = {0: 'sao_goncalo', 3: 'sao_goncalo',
                1: 'icarai', 5: 'icarai'}.get(dia)
    return next((loc for loc in locations
                 if loc.get('id') == local_id
                 and number(loc.get('min_c')) and number(loc.get('max_c'))), None) if local_id else None


def gancho_destaque(snapshot, locations, periodo):
    """Gancho hiperlocal protegido contra corte; substitui o gancho térmico.

    Mantém a duração do Reel e deixa intacto o resumo das seis regiões.
    """
    local = destaque_da_semana(snapshot, locations)
    if local is None:
        return None
    icarai = local['id'] == 'icarai'
    onde = 'em Icaraí, Niterói' if icarai else 'em São Gonçalo'
    selo = 'ICARAÍ · NITERÓI' if icarai else 'SÃO GONÇALO'
    periodo_na_tela = 'HOJE' if periodo == 'hoje' else 'AMANHÃ'
    # A abertura noturna já diz 'amanhã'; não repetir na narração.
    inicio = 'Hoje, ' if periodo == 'hoje' else ''
    lugar = onde if inicio else onde[0].upper() + onde[1:]
    fala = (f"{inicio}{lugar}: mínima de {local['min_c']:g} e "
            f"máxima de {local['max_c']:g} graus.")
    return batida(fala, 'gancho', numero=f"{local['max_c']:g}°",
                  sub=f"{selo} · {periodo_na_tela}", destaque_local=True)


def rio_antes_de_sair(snapshot, incerto):
    """Batidas com cartao proprio, em vez de um paragrafo sobre o apresentador.

    O formato devolvia UMA fala com tipo 'nenhum': o render nao tinha o que
    desenhar e o Reel virava locucao sobre fundo parado. Agora cada informacao
    tem a sua batida e o seu cartao — e nenhuma batida nasce sem o dado que ela
    mostra, entao coleta incompleta encurta o Reel em vez de inventar numero.
    """
    dados = build_script(snapshot)
    locs = snapshot['forecast']['today']['locations']
    quente, frio, chuvoso = dados['hottest'], dados['coolest'], dados['wettest']
    contraste = regional_contrast(locs)
    # Abre SEM cartao de proposito. Gancho, resumo e CTA sao altos e tiram o
    # apresentador de cena; se todas as batidas fossem dessas, a locucao inteira
    # sairia sobre um cenario vazio. A abertura mostra o apresentador.
    batidas = [abertura_chuva_24h(snapshot['forecast']['today'], 'hoje') or batida(gancho_rotativo(locs, snapshot['forecast']['today'].get('date'), 'hoje', ancora=destaque_da_semana(snapshot, locs), canal="previsao-rj"))]
    destaque = gancho_destaque(snapshot, locs, 'hoje')
    if destaque is not None:
        batidas.append(destaque)
    elif contraste['temperature']['relevant']:
        vao = contraste['temperature']['spread']
        batidas.append(batida(
            f"Hoje a temperatura muda pela região: {vao:g} graus separam "
            f"{quente['name']} de {frio['name']}.",
            'gancho', numero=f'{vao:g}°', sub='DE DIFERENÇA NA REGIÃO'))
    else:
        batidas.append(batida(
            f"No Rio, a máxima prevista chega a {quente['max_c']:g} graus {em_local(quente['name'])}.",
            'gancho', numero=f"{quente['max_c']:g}°", sub='MÁXIMA PREVISTA HOJE'))
    resumo = batida_resumo(locs, 'HOJE NA REGIÃO', data_publicacao=snapshot['forecast']['today'].get('date'))
    if resumo:
        batidas.append(resumo)
    if chuvoso:
        pct = chuvoso['rain_probability_pct']
        batidas.append(batida(
            f"{em_local(chuvoso['name'], inicio=True)}, a chance de chuva no dia é de {pct:g} por cento. "
            'Não significa chuva o dia inteiro.',
            'gancho', numero=f'{pct:g}%', sub='CHANCE DE CHUVA'))
    else:
        batidas.append(batida('A probabilidade de chuva não está disponível nesta coleta.'))
    if contraste['gust']['relevant']:
        alta = contraste['gust']['high']
        batidas.append(batida(
            f"Atenção ao vento: rajadas de até {alta['value']:g} quilômetros por hora "
            f"{em_local(alta['name'])}.",
            'alerta', titulo='VENTO', detalhe=f"até {alta['value']:g} km/h {em_local(alta['name'])}"))
    batidas.append(batida(engajamento_rotativo(snapshot['forecast']['today'].get('date'), 'hoje', canal="previsao-rj"), 'cta', chamada='DIGITE SUA CIDADE OU BAIRRO'))
    return batidas


def amanha_no_rio(snapshot, incerto):
    """Reel da noite (Bia, 18h): como fica o tempo AMANHÃ.

    Mesma espinha do `rio_antes_de_sair`, lendo o bloco `tomorrow` do snapshot:
    abertura sem cartão, gancho de temperatura, as seis previsões, chance de
    chuva, vento (se relevante) e o fecho. Nenhuma batida sem o dado dela.
    """
    bloco = snapshot['forecast'].get('tomorrow') or {}
    locs = bloco.get('locations') or []
    temps = [e for e in locs if number(e.get('max_c'))]
    if not temps:
        raise ValueError('Sem temperatura válida para amanhã')
    quente = max(temps, key=lambda e: e['max_c'])
    chuvas = [e for e in locs if number(e.get('rain_probability_pct'))]
    contraste = regional_contrast(locs)
    batidas = [abertura_chuva_24h(bloco, 'amanhã') or batida(gancho_rotativo(locs, bloco.get('date'), 'amanhã', ancora=destaque_da_semana(snapshot, locs), canal="previsao-rj"))]
    destaque = gancho_destaque(snapshot, locs, 'amanha')
    if destaque is not None:
        batidas.append(destaque)
    elif contraste['temperature']['relevant']:
        alto, baixo = contraste['temperature']['high'], contraste['temperature']['low']
        vao = contraste['temperature']['spread']
        batidas.append(batida(
            f"A temperatura vai mudar pela região: {vao:g} graus separam "
            f"{alto['name']} de {baixo['name']}.",
            'gancho', numero=f'{vao:g}°', sub='DE DIFERENÇA AMANHÃ'))
    else:
        batidas.append(batida(
            f"A máxima chega a {quente['max_c']:g} graus {em_local(quente['name'])}.",
            'gancho', numero=f"{quente['max_c']:g}°", sub='MÁXIMA PREVISTA AMANHÃ'))
    # Sem repetir "amanhã" em toda frase: a abertura já disse, e o selo e os
    # cartões mostram AMANHÃ na tela.
    resumo = batida_resumo(locs, 'AMANHÃ NA REGIÃO', data_publicacao=snapshot['forecast']['today'].get('date'))
    if resumo:
        batidas.append(resumo)
    if chuvas:
        molhado = max(chuvas, key=lambda e: e['rain_probability_pct'])
        pct = molhado['rain_probability_pct']
        batidas.append(batida(
            f"{em_local(molhado['name'], inicio=True)}, a chance de chuva amanhã é de {pct:g} por cento.",
            'gancho', numero=f'{pct:g}%', sub='CHANCE DE CHUVA AMANHÃ'))
    else:
        batidas.append(batida('A probabilidade de chuva para amanhã não está disponível nesta coleta.'))
    if contraste['gust']['relevant']:
        alta = contraste['gust']['high']
        batidas.append(batida(
            f"Atenção ao vento: rajadas de até {alta['value']:g} quilômetros por hora "
            f"{em_local(alta['name'])}.",
            'alerta', titulo='VENTO AMANHÃ',
            detalhe=f"até {alta['value']:g} km/h {em_local(alta['name'])}"))
    batidas.append(batida(engajamento_rotativo(bloco.get('date'), 'amanhã', canal="previsao-rj"), 'cta', chamada='DIGITE SUA CIDADE OU BAIRRO'))
    return batidas


def _maior(locais, campo):
    com = [l for l in locais if number(l.get(campo))]
    return max(com, key=lambda l: l[campo]) if com else None


def cartao_do_giro(giro, falados, chamada):
    """Quadro com um lugar de cada região; `falados` são os lidos em voz alta."""
    cidades = [{'nome': l['name'], 'min': l['min_c'], 'max': l['max_c'], 'id': l['id'],
                'regiao': l['regiao'], 'giro': True,
                **({'prob_chuva': l['rain_probability_pct']} if number(l.get('rain_probability_pct')) else {}),
                **({'chuva_mm': l['rain_mm']} if number(l.get('rain_mm')) else {})} for l in giro]
    lidos = ' '.join(f"{l['name']}, {l['max_c']:g}." for l in falados)
    return batida(f'{chamada} {lidos}', 'resumo', cidades=cidades, titulo='GIRO PELO ESTADO')


def falas_do_giro(giro, locais, topico):
    """(abertura, cartão do giro, destaque do tópico ou None).

    Abre com um lugar por dia; o cartão traz os lugares das outras regiões. A
    máxima é a medida comum: vale para o estado inteiro, chova ou não.
    """
    abre = giro[0]
    abertura = f"{em_local(abre['name'], inicio=True)}, máxima de {abre['max_c']:g} graus."
    cartao = cartao_do_giro(giro, giro[1:], 'Agora, as máximas pelo estado.')
    todos = list({l['id']: l for l in [*locais, *giro]}.values())
    destaque = None
    if topico in {'chuva', 'janela_chuva'}:
        alto = _maior(todos, 'rain_probability_pct')
        if alto and alto['rain_probability_pct'] >= 30:
            destaque = (f"A maior chance de chuva é {em_local(alto['name'])}: "
                        f"{alto['rain_probability_pct']:g} por cento.")
    elif topico == 'vento':
        alto = _maior(todos, 'wind_gust_max_kmh')
        if alto:
            destaque = (f"As rajadas mais fortes são {em_local(alto['name'])}: "
                        f"até {alto['wind_gust_max_kmh']:g} quilômetros por hora.")
    return abertura, cartao, destaque


def batida_resumo(locations, titulo, quando='', *, data_publicacao=None):
    """Cartão das seis previsões obrigatórias (ver editorial/cinco.py)."""
    cidades = cinco_regioes(locations, data_publicacao=data_publicacao)
    if not cidades:
        return None
    return batida(fala_resumo(cidades, quando), 'resumo', cidades=cidades, titulo=titulo)


def prepare(snapshot, format='rio_antes_de_sair', reference=None, history=None, topic=None):
    """`topic` vem da pauta escolhida: sem ele, `chove_onde` podia desenhar
    'chuva' enquanto a legenda (que segue a pauta) falava de 'temperatura' —
    a fila usa histórico na nota e o render não."""
    options = [c for c in evaluate(snapshot, history, reference) if c['format'] == format and c['status'] == 'ready']
    if topic:
        options = [c for c in options if c['topic'] == topic]
    if not options:
        raise ValueError(f'Formato {format} (tópico {topic or "qualquer"}) sem candidato válido e atualizado')
    candidate = options[0]
    locs = [e for e in snapshot['forecast']['today']['locations'] if e['id'] in candidate['location_ids']]
    if format == 'rio_antes_de_sair':
        return {'title': TITLES[format], 'candidate': candidate, 'publication': False,
                'beats': rio_antes_de_sair(snapshot, candidate['language'] == 'probabilistic')}
    if format == 'amanha_no_rio':
        return {'title': TITLES[format], 'candidate': candidate, 'publication': False,
                'beats': amanha_no_rio(snapshot, candidate['language'] == 'probabilistic')}
    lines = []
    cartao_giro = None
    if format == 'chove_onde':
        topic = candidate['topic']
        metric, unit = {'temperatura':('max_c','graus'), 'vento':('wind_gust_max_kmh','quilômetros por hora'),
                        'chuva':('rain_probability_pct','por cento')} .get(topic, ('rain_mm', 'milímetros'))
        # A cidade que abre muda todo dia; ver editorial/rodizio.py.
        hoje = snapshot['forecast']['today']
        locs = ordenar_abertura(hoje['locations'], candidate['location_ids'], topic, hoje.get('date'))
        janelas = []   # (leitura, [nomes]) na ordem em que aparecem
        giro = giro_do_dia(snapshot)
        if giro:
            abertura, cartao_giro, destaque = falas_do_giro(giro, hoje['locations'], topic)
            lines.append(abertura)
            pos_giro = len(lines)
            if destaque:
                lines.append(destaque)
        for loc in locs[:3]:
            value = loc.get(metric)
            if number(value) and not giro:
                label = {'temperatura':'máxima', 'vento':'rajadas', 'chuva':'probabilidade de chuva no dia'}.get(topic,'volume previsto no dia')
                lines.append(f"{em_local(loc['name'], inicio=True)}, {label} de {value:g} {unit}.")
            # Horário só das cidades da pauta: o Reel não alonga com o rodízio.
            if (loc.get('rain_window') and topic in {'chuva','janela_chuva'}
                    and loc['id'] in candidate['location_ids']):
                leitura = janela_legivel(loc['rain_window'], hora_agora())
                if not leitura:
                    continue
                grupo = next((g for g in janelas if g[0] == leitura), None)
                if grupo:
                    grupo[1].append(loc['name'])
                else:
                    janelas.append((leitura, [loc['name']]))
        # Uma frase por horário, com todos os bairros que o compartilham: o
        # Reel de 15/09/2026 repetia "das vinte e uma às vinte e três horas"
        # bairro a bairro.
        for leitura, nomes in janelas:
            onde = em_locais(nomes, inicio=True)
            if leitura['tipo'] == 'faixa':
                resto = '; pode haver intervalos sem chuva.'
                lines.append((
                    f"{onde}, a chuva é mais provável "
                    + faixa_falada(leitura['inicio'], leitura['fim']) + resto,
                    f"{onde}, a chuva é mais provável "
                    + faixa_escrita(leitura['inicio'], leitura['fim']) + resto))
            else:
                resto = (f", com {leitura['probabilidade']:g} por cento; "
                         'pode haver intervalos sem chuva.')
                lines.append((
                    f"{onde}, a maior probabilidade é " + pico_falado(leitura['hora']) + resto,
                    f"{onde}, a maior probabilidade é " + pico_escrito(leitura['hora']) + resto))
        if topic in {'chuva','janela_chuva'}: lines.append('Probabilidade não indica chuva contínua durante todo o período.')
    elif format == 'fim_de_semana':
        for block in snapshot['forecast'].values():
            if not isinstance(block, dict) or block.get('date') not in candidate['extra']['dates']: continue
            values = [e for e in block['locations'] if number(e.get('max_c'))]
            if not values: raise ValueError('Fim de semana com dia sem dados')
            # A faixa de máximas de cada dia sai no cartão das cinco previsões
            # (resumo), inserido abaixo — repetir aqui dobraria a mesma frase.
        lines.append('Confira as próximas atualizações: o cenário pode mudar até o fim de semana.')
    elif format == 'vai_ao_jogo':
        event = candidate['extra']['event']; start,end = stamp(event['start_at']),stamp(event['end_at'])
        loc = locs[0]
        lines.append(f"Vai a {event['name']}? Confira a previsão para {loc['name']}.")
        for label, a, b in [('chegada',start-timedelta(hours=2),start),('evento',start,end),('saída',end,end+timedelta(hours=2))]:
            all_rows = [r for block in snapshot['forecast'].values() if isinstance(block,dict)
                        for e in block.get('locations',[]) if e['id']==loc['id'] for r in e.get('hourly',[])]
            rows = [r for r in all_rows if a<=stamp(r['time'])<b and number(r.get('precipitation_probability'))]
            if not rows: raise ValueError(f'Sem previsão para a janela de {label}')
            lines.append(f"Na {label}, a maior probabilidade de chuva por hora é de {max(r['precipitation_probability'] for r in rows):g} por cento.")
    elif format == 'vai_dar_praia':
        # Exige vínculo por local; um status global não autoriza praia específica.
        sea = snapshot['marine'].get('data',{}).get('points',{})
        reports = snapshot['beach_status'].get('data',{}).get('points',{})
        for loc in locs[:2]:
            report = reports.get(loc['id'],{})
            if not report.get('source_url','').startswith('https://') or not report.get('valid_until'):
                raise ValueError('Boletim oficial da praia sem origem ou validade')
            current = stamp(candidate['created_at'])
            if stamp(report['valid_until'])<=current: raise ValueError('Boletim de praia vencido')
            point=sea.get(loc['id'],{})
            if point.get('date')!=snapshot['forecast']['today'].get('date'): raise ValueError('Ondas fora da data consultada')
            wave = point.get('wave_height_max')
            if not number(wave): raise ValueError('Ondas indisponíveis para a praia')
            lines.append(f"{em_local(loc['name'], inicio=True)}, ondas modeladas de até {wave:g} metros. O boletim oficial informa: {report.get('classification','não informada')}.")
        lines.append('A previsão do tempo não determina segurança para banho. Confira a sinalização e os avisos locais.')
    if not lines: raise ValueError('Nenhuma fala sustentada pelos dados')
    # A confiança dos dados controla os vetos e a linguagem no motor editorial;
    # não acrescentar aviso genérico de incerteza à abertura do vídeo.
    lines.append(CTA_PREVISAO)
    beats=[batida(line[0], legenda=line[1]) if isinstance(line, tuple) else batida(line) for line in lines]
    beats[-1] = batida(CTA_PREVISAO, 'cta', chamada='DIGITE SUA CIDADE OU BAIRRO')
    # Todo Reel mostra as seis previsões obrigatórias, antes do fecho.
    resumos = []
    if format == 'fim_de_semana':
        for block in snapshot['forecast'].values():
            if not isinstance(block, dict) or block.get('date') not in candidate['extra']['dates']:
                continue
            dia = 'SÁBADO' if stamp(block['date']+'T12:00:00-03:00').weekday()==5 else 'DOMINGO'
            resumos.append(batida_resumo(block['locations'], f'{dia} NA REGIÃO', f'No {dia.lower()}', data_publicacao=snapshot['forecast']['today'].get('date')))
        # Os dias vêm antes do aviso de que o cenário pode mudar.
        posicao = len(beats) - 2
    else:
        resumos.append(batida_resumo(snapshot['forecast']['today']['locations'], 'HOJE NA REGIÃO', data_publicacao=snapshot['forecast']['today'].get('date')))
        posicao = len(beats) - 1
    for r in reversed(resumos):
        if r:
            beats.insert(max(posicao, 0), r)
    if cartao_giro:
        beats.insert(pos_giro, cartao_giro)
    if format == 'fim_de_semana' and beats[0]['tipo'] == 'resumo':
        # Abre sem cartão (o apresentador precisa aparecer na primeira batida).
        beats.insert(0, batida('Veja como fica o fim de semana no Rio.'))
    if format == 'chove_onde':
        if cartao_giro:
            beats[0] = gancho_manha(snapshot)
        else:
            beats.insert(0, gancho_manha(snapshot))
        # O quadro metropolitano é a primeira cena após a manchete factual.
        quadro = next((b for b in beats if b['tipo'] == 'resumo'
                       and b['dados'].get('titulo') == 'HOJE NA REGIÃO'), None)
        if quadro:
            beats.remove(quadro)
            beats.insert(1, quadro)
    return {'title':TITLES[format], 'candidate':candidate,'beats':beats,'publication':False}

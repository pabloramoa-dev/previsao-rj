"""As seis previsões que todo Reel mostra (decisão do proprietário, 16/09/2026).

Todo Reel, de qualquer apresentador e de qualquer formato, mostra pelo menos
seis previsões na tela, sempre cobrindo:

    Niterói · Centro do Rio · Zona Sul · Zona Norte · Baixada · Campo Grande

Cada região é representada pelo ponto-âncora dela na coleta (sample_tier 1 em
config/locais_rj.yaml). Se o ponto preferido faltar, vale outro da mesma zona.
Se a região inteira faltar na coleta, a vaga é preenchida por outro ponto
coletado, com o nome REAL dele: número de uma região nunca é inventado nem
emprestado de outra.
"""
from __future__ import annotations

import math
import os
from datetime import date
from typing import Any

MINIMO = 6

# (rótulo na tela, ids preferidos em ordem, zonas aceitas como reserva)
REGIOES: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    ('Niterói', ('icarai', 'niteroi_centro', 'piratininga', 'sao_francisco', 'charitas',
                 'camboinhas', 'itaipu', 'itacoatiara'), ('niteroi_baia', 'niteroi_oceanica')),
    ('Centro do Rio', ('centro_rio', 'lapa', 'gloria', 'saude_gamboa'), ('centro',)),
    ('Zona Sul', ('copacabana', 'ipanema', 'botafogo', 'flamengo', 'leblon', 'urca'), ('zona_sul',)),
    ('Zona Norte', ('meier', 'madureira', 'iraja', 'penha', 'ilha_do_governador'), ('zona_norte',)),
    ('Baixada', ('duque_de_caxias', 'nova_iguacu', 'sao_joao_de_meriti', 'belford_roxo',
                 'nilopolis', 'mesquita'), ('baixada',)),
    ('Campo Grande', ('campo_grande',), ()),
)


def _valido(loc: dict[str, Any]) -> bool:
    return all(isinstance(loc.get(k), (int, float)) and math.isfinite(loc[k])
               for k in ('min_c', 'max_c'))


def relevancia(loc):
    """Faixas editoriais, não classificação oficial de alertas.
    Empates preservam o rodízio; dados ausentes não geram prioridade.
    """
    def n(campo, default=0):
        v = loc.get(campo)
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else default

    chuva, rajada = n('rain_mm'), n('wind_gust_max_kmh')
    calor = max(n('max_c'), n('apparent_max_c'))
    frio = n('min_c', 99)
    if chuva >= 50 or rajada >= 80 or calor >= 40 or frio <= 5:
        return 3
    if chuva >= 30 or rajada >= 60 or calor >= 37 or frio <= 10:
        return 2
    if chuva >= 15 or rajada >= 45 or calor >= 35 or frio <= 13:
        return 1
    return 0


def _priorizar(candidatos, slot):
    if not candidatos:
        return None
    offset = (slot or 0) % len(candidatos)
    rodizio = candidatos[offset:] + candidatos[:offset]
    return max(rodizio, key=relevancia)


def _linha(nome: str, loc: dict[str, Any], regiao: str | None) -> dict[str, Any]:
    row = {'nome': nome, 'min': loc['min_c'], 'max': loc['max_c'],
           'id': loc.get('id'), 'regiao': regiao}
    for source, target in (('rain_probability_pct', 'prob_chuva'),
                           ('rain_mm', 'chuva_mm'),
                           ('wind_gust_max_kmh', 'vento_kmh')):
        val = loc.get(source)
        if isinstance(val, (float, int)) and not isinstance(val, bool) and math.isfinite(val):
            row[target] = val
    return row


# Sexta é sempre Cabo Frio; os demais municípios avançam em rodízio.
LAGOS_RODIZIO = ("arraial_do_cabo","armacao_dos_buzios","saquarema","araruama","sao_pedro_da_aldeia","iguaba_grande","marica","casimiro_de_abreu","rio_das_ostras")
LAGOS_IDS = frozenset((*LAGOS_RODIZIO, 'cabo_frio'))


def _turno():
    return int(os.environ.get('PREVISAO_RJ_HORA_ALVO', '6') == '18')


def _slot(data_publicacao):
    try:
        return (date.fromisoformat(str(data_publicacao)[:10]).toordinal() - 1) * 2 + _turno()
    except (TypeError, ValueError):
        return None


def cidade_lagos(data_publicacao):
    """Dia local de publicação, inclusive no boletim noturno de amanhã."""
    try:
        dia = date.fromisoformat(str(data_publicacao)[:10])
    except (TypeError, ValueError):
        return None
    semana, dia_semana = divmod(dia.toordinal() - 1, 7)
    if dia_semana == 4:
        return 'cabo_frio'
    indice = semana * 6 + dia_semana - (dia_semana > 4)
    return LAGOS_RODIZIO[(indice * 2 + _turno()) % len(LAGOS_RODIZIO)]


def linha_lagos(locations, data_publicacao):
    escolhido = cidade_lagos(data_publicacao)
    local = next((l for l in locations if l.get('id') == escolhido and _valido(l)), None)
    candidatos = [l for l in locations if l.get('id') in LAGOS_IDS and _valido(l)]
    if escolhido != 'cabo_frio' or local is None:
        candidatos.sort(key=lambda l: (l.get('id') != escolhido, str(l.get('id'))))
        if candidatos:
            local = max(candidatos, key=relevancia)
    if local is None:
        return None
    nome = 'Búzios' if local.get('id') == 'armacao_dos_buzios' else local['name']
    return _linha(nome, local, 'Região dos Lagos')


def cinco_regioes(locations: list[dict[str, Any]], minimo: int = MINIMO, *, data_publicacao=None) -> list[dict[str, Any]]:
    """Linhas do cartão: seis regiões fixas, com complemento se faltar alguma.

    O nome da função foi mantido para não quebrar os importadores existentes.
    """
    validos = [l for l in locations if _valido(l)]
    por_id = {l.get('id'): l for l in validos}
    usados: set[str] = set()
    linhas: list[dict[str, Any]] = []
    slot = _slot(data_publicacao)
    for rotulo, ids, zonas in REGIOES:
        candidatos = [por_id[i] for i in ids if i in por_id and i not in usados]
        candidatos.extend(sorted((l for l in validos if l.get('zone') in zonas
                                  and l.get('id') not in usados
                                  and l.get('id') not in ids), key=lambda l: str(l.get('id'))))
        escolhido = _priorizar(candidatos, slot)
        if escolhido is not None:
            usados.add(escolhido.get('id'))
            linhas.append(_linha(rotulo, escolhido, rotulo))
    restantes = sorted(validos, key=lambda l: str(l.get('id')))
    if slot is not None and restantes:
        offset = slot % len(restantes)
        restantes = restantes[offset:] + restantes[:offset]
    restantes.sort(key=relevancia, reverse=True)
    for loc in restantes:
        if len(linhas) >= minimo:
            break
        if loc.get('id') in usados or loc.get('id') in LAGOS_IDS:
            continue
        usados.add(loc.get('id'))
        linhas.append(_linha(loc['name'], loc, None))
    sg = por_id.get('sao_goncalo')
    if sg and sg['id'] not in usados and _turno() == 0:
        linhas.append(_linha(sg['name'], sg, 'São Gonçalo'))
        usados.add(sg['id'])
    # Alterna a abertura entre as regiões metropolitanas; Lagos fica como
    # complemento, sem dominar a primeira linha quando há outras regiões.
    if slot is not None and linhas:
        offset = slot % len(linhas)
        linhas = linhas[offset:] + linhas[:offset]
    lagos = linha_lagos(locations, data_publicacao)
    if lagos is not None:
        linhas.append(lagos)
    # A ordenação estável mantém o rodízio em condições equivalentes.
    linhas.sort(key=lambda l: relevancia(por_id.get(l['id'], {})), reverse=True)
    return linhas


def faltando(linhas: list[dict[str, Any]]) -> list[str]:
    """Regiões obrigatórias que não entraram (para o log do render)."""
    presentes = {l['regiao'] for l in linhas}
    return [r for r, _, _ in REGIOES if r not in presentes]


# Na fala, o nome curto: o cartão já diz "Centro do Rio".
FALADO = {'Centro do Rio': 'Centro'}


def fala_resumo(linhas: list[dict[str, Any]], quando: str = '') -> str:
    """Frase curta para o cartão: as regiões e a faixa das máximas.

    Curta de propósito — o Reel tem teto de 40 s (e o roteiro, de ~80
    palavras) e o cartão já mostra cada número. Ex.: "Niterói, Centro, Zona
    Sul, Zona Norte, Baixada e Campo Grande: de 27 a 36 graus."
    """
    lagos = next((l for l in linhas if l.get('regiao') == 'Região dos Lagos'), None)
    base = [l for l in linhas if l.get('regiao') != 'Região dos Lagos']
    if not base and lagos:
        return f"Região dos Lagos, {lagos['nome']}: de {lagos['min']:g} a {lagos['max']:g} graus."
    nomes = [FALADO.get(l['nome'], l['nome']) for l in base]
    lista = nomes[0] if len(nomes) == 1 else ', '.join(nomes[:-1]) + ' e ' + nomes[-1]
    maximas = [l['max'] for l in base]
    lo, hi = min(maximas), max(maximas)
    faixa = f'máxima de {lo:g} graus' if lo == hi else f'de {lo:g} a {hi:g} graus'
    prefixo = f'{quando.strip()}, em ' if quando.strip() else ''
    texto = f'{prefixo}{lista}: {faixa}.'
    if lagos:
        texto += f" Região dos Lagos, {lagos['nome']}: de {lagos['min']:g} a {lagos['max']:g} graus."
    return texto[0].upper() + texto[1:]

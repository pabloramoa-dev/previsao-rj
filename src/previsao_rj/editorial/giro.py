"""Giro pelo estado: um lugar de cada região do RJ por vídeo.

`config/rodizio_estado.yaml` traz os municípios (a capital por bairros) em seis
grupos. Cada grupo anda um passo por dia, então todo vídeo passa por todas as
regiões. O Reel das 18h está meio ciclo à frente do das 6h: mostra outros
lugares, com a previsão de AMANHÃ. De manhã, o lugar que abre o vídeo troca de
grupo todo dia.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from typing import Any

from .. import config

MINIMO = 4      # com menos lugares que isso, vale a abertura antiga (rodizio.py)


@lru_cache(maxsize=None)
def grupos() -> tuple[dict[str, Any], ...]:
    return tuple(config._read_yaml('rodizio_estado.yaml')['grupos'])


def lugares_do_dia(data, noite: bool = False) -> list[dict[str, Any]]:
    """Um lugar por grupo. `data` é o dia da PUBLICAÇÃO, de manhã e à noite."""
    dia = date.fromisoformat(str(data)[:10]).toordinal()
    gs = grupos()
    def passo(total):
        return (dia + (total // 2 if noite else 0)) % total

    hoje = [dict(g['locais'][passo(len(g['locais']))], zone=g['id'], regiao=g['nome'],
                 spatial_fit='medio', sample_tier=3) for g in gs]
    # O passo extra a cada volta evita que um grupo abra sempre nos mesmos lugares.
    abre = (dia + dia // len(gs)) % len(gs)
    return hoje[abre:] + hoje[:abre]


def do_snapshot(snapshot, noite: bool = False) -> list[dict[str, Any]]:
    """Previsão dos lugares do vídeo (hoje às 6h, amanhã às 18h), na ordem.

    [] se faltar dado demais: o vídeo sai sem o giro.
    """
    previsao = snapshot.get('forecast') or {}
    bloco = previsao.get('tomorrow' if noite else 'today') or {}
    por_id = {l.get('id'): l for l in (bloco.get('locations') or [])}
    por_id.update({l.get('id'): l for l in (bloco.get('giro') or [])})
    try:
        plano = lugares_do_dia((previsao.get('today') or {}).get('date'), noite)
    except (TypeError, ValueError):
        return []
    saida = [dict(por_id[l['id']], name=l['name'], regiao=l['regiao'])
             for l in plano if l['id'] in por_id
             and all(isinstance(por_id[l['id']].get(k), (int, float)) for k in ('min_c', 'max_c'))]
    return saida if len(saida) >= MINIMO else []

"""Giro pelo estado: um lugar de cada região do RJ por dia, no Reel da manhã.

`config/rodizio_estado.yaml` traz os 92 municípios (a capital por bairros) em
seis grupos. Cada grupo anda um passo por dia, então todo vídeo passa por todas
as regiões e o estado inteiro aparece no tamanho do maior grupo. O lugar que
ABRE o vídeo troca de grupo todo dia.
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


def lugares_do_dia(data) -> list[dict[str, Any]]:
    """Os lugares do dia, um por grupo; o primeiro é o que abre o vídeo."""
    dia = date.fromisoformat(str(data)[:10]).toordinal()
    gs = grupos()
    hoje = [dict(g['locais'][dia % len(g['locais'])], zone=g['id'], regiao=g['nome'],
                 spatial_fit='medio', sample_tier=3) for g in gs]
    # O passo extra a cada volta evita que um grupo abra sempre nos mesmos lugares.
    abre = (dia + dia // len(gs)) % len(gs)
    return hoje[abre:] + hoje[:abre]


def do_snapshot(snapshot) -> list[dict[str, Any]]:
    """Previsão de hoje dos lugares do dia, na ordem; [] se faltar dado demais."""
    bloco = (snapshot.get('forecast') or {}).get('today') or {}
    por_id = {l.get('id'): l for l in (bloco.get('locations') or [])}
    por_id.update({l.get('id'): l for l in (bloco.get('giro') or [])})
    try:
        plano = lugares_do_dia(bloco.get('date'))
    except (TypeError, ValueError):
        return []
    saida = [dict(por_id[l['id']], name=l['name'], regiao=l['regiao'])
             for l in plano if l['id'] in por_id
             and all(isinstance(por_id[l['id']].get(k), (int, float)) for k in ('min_c', 'max_c'))]
    return saida if len(saida) >= MINIMO else []

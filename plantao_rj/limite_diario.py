"""Reserva durável por perfil/dia, antes de qualquer publicação na Meta.

A tag não é apagada em falhas: uma resposta incerta não autoriza outro vídeo.
Reel e Story da mesma edição pertencem à mesma reserva.
"""
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

TZ = ZoneInfo('America/Sao_Paulo')


def dia_local(agora):
    if agora.tzinfo is None:
        raise ValueError('Horário sem fuso')
    return agora.astimezone(TZ).date().isoformat()


def motivo_bloqueio(estado, agora):
    hoje = dia_local(agora)
    if agora.astimezone(TZ).hour < 14:
        return 'Resumo diário liberado somente a partir das 14h BRT'
    # Inclui os recibos antigos por aviso e tentativas incompletas.
    if any(str(k).startswith(hoje + ':') and v for k, v in estado.items()):
        return 'Limite diário atingido: já existe publicação ou tentativa neste dia'
    return ''


def reservar(estado, agora, uid):
    """True para um único vencedor; falhas de autenticação/rede bloqueiam."""
    motivo = motivo_bloqueio(estado, agora)
    if motivo:
        print(motivo)
        return False
    repo = os.environ.get('GITHUB_REPOSITORY', '')
    token = os.environ.get('GH_TOKEN', '')
    sha = os.environ.get('GITHUB_SHA', '')
    if repo != 'pabloramoa-dev/previsao-rj' or not token or not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise RuntimeError('Reserva diária exige repositório RJ, GH_TOKEN e GITHUB_SHA válidos')
    if not str(uid).isdecimal():
        raise ValueError('Conta inválida para reserva diária')
    ref = f'tags/alerta-diario-{uid}-{dia_local(agora)}'
    base = f'https://api.github.com/repos/{repo}/git'
    headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json'}
    def existe():
        r = requests.get(f'{base}/ref/{ref}', headers=headers, timeout=35)
        if r.status_code == 200:
            return True
        if r.status_code == 404:
            return False
        raise RuntimeError(f'Não foi possível verificar reserva diária (HTTP {r.status_code})')
    if existe():
        print('Limite diário atingido: edição já reservada no GitHub')
        return False
    # A criação de uma ref é atômica, mesmo entre runners diferentes.
    r = requests.post(f'{base}/refs', headers=headers,
                      json={'ref': 'refs/' + ref, 'sha': sha}, timeout=35)
    if r.status_code == 201:
        return True
    if r.status_code in (409, 422) and existe():
        print('Outra execução já reservou o resumo deste dia')
        return False
    raise RuntimeError(f'Não foi possível reservar resumo diário (HTTP {r.status_code})')


def conferir_dia(dia):
    if dia_local(datetime.now(TZ)) != dia:
        raise RuntimeError('A data mudou durante o processamento; não publicar edição anterior')

"""Rodízio da cidade que ABRE o Reel da manhã (pedido do dono, 26/12/2026).

O formato `chove_onde` lia o par do contraste na ordem da coleta, que é
alfabética. "Armação dos Búzios" vinha antes de quase tudo e, por ser em geral
a cidade menos quente, estava quase sempre no par: abriu 5 dos 6 Reels de
21 a 26/12/2026.

Agora a abertura segue uma lista fixa, um lugar por dia, alternando região
metropolitana e Região dos Lagos. As duas pontas do contraste continuam na
fala, logo depois. Só risco real (chuva >= 50 mm ou rajada >= 60 km/h) fura
a fila. Vídeo e legenda chamam a mesma função.

Esta é a RESERVA: no dia a dia quem abre é o giro pelo estado (giro.py), com
os 92 municípios. Ela só vale se a coleta do giro falhar.
"""
from __future__ import annotations

import math
from datetime import date

ORDEM = (
    'icarai', 'cabo_frio', 'nova_iguacu', 'marica', 'centro_rio', 'araruama',
    'sao_goncalo', 'saquarema', 'campo_grande', 'arraial_do_cabo',
    'duque_de_caxias', 'rio_das_ostras', 'copacabana', 'sao_pedro_da_aldeia',
    'madureira', 'armacao_dos_buzios', 'barra_da_tijuca', 'iguaba_grande',
    'meier', 'casimiro_de_abreu', 'tijuca',
)
CAMPO = {'temperatura': 'max_c', 'chuva': 'rain_probability_pct',
         'vento': 'wind_gust_max_kmh', 'janela_chuva': 'rain_mm'}
CHUVA_RISCO_MM = 50
RAJADA_RISCO_KMH = 60


def _num(valor):
    return (isinstance(valor, (int, float)) and not isinstance(valor, bool)
            and math.isfinite(valor))


def em_risco(locais, topico):
    """Só o risco que a própria pauta mostra: rajada em vento, volume em chuva."""
    campo, limite = {'vento': ('wind_gust_max_kmh', RAJADA_RISCO_KMH),
                     'chuva': ('rain_mm', CHUVA_RISCO_MM),
                     'janela_chuva': ('rain_mm', CHUVA_RISCO_MM)}.get(topico, (None, 0))
    graves = [l for l in locais if _num(l.get(campo)) and l[campo] >= limite]
    return max(graves, key=lambda l: l[campo]) if graves else None


def ordenar_abertura(locais, ids_da_pauta, topico, data):
    """Locais da pauta com a cidade do dia na frente (no máximo três).

    Em `janela_chuva` só abre quem tem chuva prevista na pauta; nos contrastes,
    qualquer ponto coletado que tenha o dado do tópico.
    """
    pauta = [l for l in locais if l.get('id') in set(ids_da_pauta)]
    campo = CAMPO.get(topico)
    try:
        inicio = date.fromisoformat(str(data)[:10]).toordinal() % len(ORDEM)
    except (TypeError, ValueError):
        return pauta[:3]
    if campo is None or not pauta:
        return pauta[:3]
    base = pauta if topico == 'janela_chuva' else locais
    validos = {l.get('id'): l for l in base if _num(l.get(campo))}
    fila = [validos[i] for i in ORDEM[inicio:] + ORDEM[:inicio] if i in validos]
    abre = em_risco(validos.values(), topico) or (fila[0] if fila else None)
    if abre is None:
        return pauta[:3]
    # Depois da abertura, do maior valor para o menor (igual à legenda): a
    # ordem alfabética deixaria Búzios sempre em segundo.
    resto = fila if topico == 'janela_chuva' else sorted(
        pauta, key=lambda l: l[campo] if _num(l.get(campo)) else -math.inf, reverse=True)
    return ([abre] + [l for l in resto if l['id'] != abre['id']])[:3]

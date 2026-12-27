"""Alerta RJ em 3D: exporta as falas para a ação alerta-3d (previsao-modelo) e,
depois do vídeo pronto, grava o manifesto que o publicador confere.

  python -m plantao_rj.roteiro_3d              # LEGENDA.txt, listas e roteiro_3d.json
  python -m plantao_rj.roteiro_3d --manifesto  # manifesto.json do vídeo 3D
"""
import json
import subprocess
import sys
from datetime import datetime

from plantao_rj.coletar import filtrar_cidades
from plantao_rj.renderizar import OUT, TITULOS, TZ, blocos_apresentacao, fresh, roteiro, roteiro_painel


def preparar():
    rel = json.loads((OUT / "consulta.json").read_text(encoding="utf-8"))
    return rel, fresh(rel)


def exportar():
    from plantao_rj.cemaden_contexto import complementar_legenda
    from politica_alertas import janela_escrita
    rel, e = preparar()
    oficial = e.get("fonte") in ("INMET", "Defesa Civil") or bool(e.get("avisos"))
    if e.get("avisos"):
        bia, bira, legenda, _, fonte, comentarios, lista = roteiro_painel(rel, e)
        (OUT / "LISTA_COMPLETA.txt").write_text(lista, encoding="utf-8")
        (OUT / "COMENTARIOS_PREVIA.json").write_text(json.dumps(comentarios, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        bia, bira, legenda, _, fonte = roteiro(rel, e)
    legenda = complementar_legenda(legenda, rel)
    (OUT / "LEGENDA.txt").write_text(legenda, encoding="utf-8")
    avisos = e.get("avisos") or [e]
    ini, fim = (datetime.fromisoformat(f(a[k] for a in avisos)) for f, k in ((min, "inicio"), (max, "fim")))
    quando = janela_escrita(ini, fim, datetime.now(TZ))
    beats = []
    for quem, bs in blocos_apresentacao(bia, bira):
        for b in bs:
            d = dict(b["dados"], validade_painel=b["dados"].get("validade_painel") or quando)
            if b["dados"].get("grau_alerta") and not d.get("fonte_painel"): d["fonte_painel"] = fonte
            beats.append({"tipo": b["tipo"], "quem": quem, "fala": b["fala"], "legenda": b["legenda"], "dados": d})
    r = {"oficial": oficial, "fonte": fonte, "legenda": legenda, "validade": e["fim"], "beats": beats}
    if not oficial:
        r["titulo"] = TITULOS[e["tipo"]]
        beats[0]["dados"].update(titulo=r["titulo"], detalhe=e["local"])
    (OUT / "roteiro_3d.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    limpos = [dict(a, cidades=filtrar_cidades(a.get("cidades") or [])) for a in avisos] if oficial else []
    (OUT / "consulta_3d.json").write_text(json.dumps({"avisos_oficiais": limpos}, ensure_ascii=False), encoding="utf-8")
    print("roteiro 3D:", len(beats), "falas | oficial:", oficial)


def manifesto():
    _, e = preparar()
    p = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_format", "-of", "json", str(OUT / "ALERTA.mp4")]))
    (OUT / "manifesto.json").write_text(json.dumps({"motor": "3D", "personagens": ["bia", "bira"],
        "duracao_s": float(p["format"]["duration"]), "fonte": e.get("fonte"), "cidades": e.get("cidades", [e["local"]]),
        "aviso_id": e.get("aviso_id"), "avisos": e.get("avisos", [])}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    manifesto() if "--manifesto" in sys.argv else exportar()

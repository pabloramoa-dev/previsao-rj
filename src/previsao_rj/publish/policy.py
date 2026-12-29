"""Política única também na fronteira de publicação de conteúdo especial."""
import re


def limpar_legenda(texto: str) -> str:
    texto = re.sub(r"(?<![\w/])#[\w]+", "", texto)
    texto = "\n".join(l.rstrip() for l in texto.splitlines())
    return re.sub(r"\n{3,}", "\n\n", texto).strip()

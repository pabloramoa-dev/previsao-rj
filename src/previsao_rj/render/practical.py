"""Índices úteis inspirados no Sulflu, com dados e nomes próprios do RJ."""
import math

def number(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)

def tips(locations):
    """Boletins regulares exibem fatos meteorológicos, sem conselhos."""
    return []

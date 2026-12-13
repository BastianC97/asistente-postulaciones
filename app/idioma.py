"""Detección simple de idioma (español / inglés) contando palabras frecuentes.

No necesita librerías ni API: basta para decidir en qué idioma responder.
"""
from __future__ import annotations

import re

from .perfil import normalizar

_ES = set("el la los las de del que y en un una por para con es son como tu tus te experiencia trabajo cargo has tienes cual cuales porque nuestro buscamos anos".split())
_EN = set("the and of to in a an for with is are you your we our have has what which why how experience job role years work describe tell about".split())


def detectar_idioma(texto: str, por_defecto: str = "es") -> str:
    palabras = re.findall(r"[a-z]+", normalizar(texto))
    es = sum(p in _ES for p in palabras)
    en = sum(p in _EN for p in palabras)
    if es == en:
        return por_defecto
    return "en" if en > es else "es"

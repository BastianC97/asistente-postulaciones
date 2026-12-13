"""Reglas que revisan cada respuesta ANTES de mostrarla.

El LLM puede equivocarse o "adornar" el perfil. Estas reglas son código normal,
no IA: si una respuesta afirma algo que el perfil dice que no sé, se rechaza
y se le pide al modelo que la corrija.
"""
from __future__ import annotations

import re

from .perfil import Perfil, normalizar

# Señales de que la frase reconoce que NO tengo esa experiencia (español e inglés).
NEGACION = re.compile(
    r"\bno\b|\bnunca\b|sin experiencia|aun no|todavia|me falta|aprend|estudiando|"
    r"conozco el concepto|he leido|me interesa|quiero|explorando|"
    r"\bnot\b|n['’]t\b|\bnever\b|\bwithout\b|\byet\b|learning|studying|eager to learn|"
    r"familiar with the concept|read about|interested in|exploring|would like to"
)
# Señales de que la frase aclara que es nivel académico o de curso.
ACADEMICO = re.compile(
    r"academ|universidad|duoc|curso|estudi|basic|nivel|aprend|"
    r"university|college|course|studied|school|level|learning"
)
# Años de experiencia mencionados (no puedo decir más de los que tengo).
# Acepta "2 años", "1,5 años", "dos años", "un año y medio", "2 years", "two years", "a year and a half".
NUMEROS = {"un": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "diez": 10,
           "a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "ten": 10}
ANIOS = re.compile(
    r"\b(\d+(?:[.,]\d+)?|" + "|".join(NUMEROS) + r")\s*(?:\+\s*)?(?:anos?|years?)"
    r"(\s*(?:y\s*medio|and\s*a\s*half))?"
)
PALABRA_EXPERIENCIA = re.compile(r"experiencia|experience")
TRABAJO_ACTUAL = ("trabajo actual", "empleo actual", "actualmente trabajo en",
                  "current job", "current role", "current position", "currently work", "currently working at")


def _a_numero(texto: str, medio: str | None) -> float:
    n = float(texto.replace(",", ".")) if texto[0].isdigit() else NUMEROS[texto]
    return n + 0.5 if medio else n


def _frases(texto: str) -> list[str]:
    return [f for f in re.split(r"(?<=[.!?;])\s+|\n+", texto) if f.strip()]


def revisar(respuesta: str, perfil: Perfil, max_caracteres: int | None = None) -> list[str]:
    """Devuelve la lista de problemas encontrados. Vacía = respuesta OK.

    Todo sale del perfil: años de experiencia, si tiene trabajo actual y lo que no tiene."""
    problemas: list[str] = []
    max_anios = perfil.anios_experiencia

    if max_caracteres and len(respuesta) > max_caracteres:
        problemas.append(f"Tiene {len(respuesta)} caracteres y el máximo es {max_caracteres}.")

    for frase in _frases(respuesta):
        f = normalizar(frase)
        for h in perfil.detectar(frase):
            if h.nivel == "ninguna" and not NEGACION.search(f):
                problemas.append(f"Afirma experiencia en {h.nombre}, que no está en el perfil: «{frase.strip()}»")
            elif h.nivel == "academico" and not ACADEMICO.search(f):
                problemas.append(f"{h.nombre} es solo nivel académico y la frase no lo aclara: «{frase.strip()}»")
        for m in ANIOS.finditer(f):
            if PALABRA_EXPERIENCIA.search(f) and _a_numero(m.group(1), m.group(2)) > max_anios:
                problemas.append(f"Dice «{m.group(0)}» de experiencia; lo real es {max_anios:g} años.")

    t = normalizar(respuesta)
    if perfil.trabajo_actual is None and any(x in t for x in TRABAJO_ACTUAL):
        problemas.append("Habla de un trabajo actual, pero hoy la persona no está trabajando.")

    return problemas

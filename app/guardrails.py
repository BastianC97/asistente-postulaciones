"""Reglas que revisan cada respuesta ANTES de mostrarla.

El LLM puede equivocarse o "adornar" el perfil. Estas reglas son código normal,
no IA: si una respuesta afirma algo que el perfil dice que no sé, se rechaza
y se le pide al modelo que la corrija.
"""
from __future__ import annotations

import re

from .perfil import Perfil, normalizar

# Señales de que la frase reconoce que NO tengo esa experiencia.
NEGACION = re.compile(
    r"\bno\b|\bnunca\b|sin experiencia|aun no|todavia|me falta|aprend|estudiando|"
    r"conozco el concepto|he leido|me interesa|quiero|explorando"
)
# Señales de que la frase aclara que es nivel académico o de curso.
ACADEMICO = re.compile(r"academ|universidad|duoc|curso|estudi|basic|nivel|aprend")
# Años de experiencia mencionados (no puedo decir más de los que tengo).
# Acepta "2 años", "1,5 años", "dos años", "un año y medio".
NUMEROS = {"un": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "diez": 10}
ANIOS = re.compile(r"(\d+(?:[.,]\d+)?|" + "|".join(NUMEROS) + r")\s*(?:\+\s*)?anos?(\s*y\s*medio)?")


def _a_numero(texto: str, medio: str | None) -> float:
    n = float(texto.replace(",", ".")) if texto[0].isdigit() else NUMEROS[texto]
    return n + 0.5 if medio else n


def _frases(texto: str) -> list[str]:
    return [f for f in re.split(r"(?<=[.!?;])\s+|\n+", texto) if f.strip()]


def revisar(respuesta: str, perfil: Perfil, max_caracteres: int | None = None,
            max_anios: float = 1.5) -> list[str]:
    """Devuelve la lista de problemas encontrados. Vacía = respuesta OK."""
    problemas: list[str] = []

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
            if "experiencia" in f and _a_numero(m.group(1), m.group(2)) > max_anios:
                problemas.append(f"Dice «{m.group(0)}» de experiencia; lo real es {max_anios:g} años.")

    t = normalizar(respuesta)
    if any(x in t for x in ("trabajo actual", "empleo actual", "actualmente trabajo en", "actualmente en oriont")):
        problemas.append("Habla de un trabajo actual, pero hoy no está trabajando (Oriont terminó en mar 2026).")

    return problemas

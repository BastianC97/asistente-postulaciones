"""Borra datos personales antes de enviar texto a la IA.

En el plan gratis de Gemini, Google puede revisar lo que se envía. Por eso el
RUT, el teléfono, el correo y la dirección se reemplazan por marcadores.
Son reglas simples (expresiones regulares): cubren los formatos chilenos comunes.
"""
from __future__ import annotations

import re

RUT = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}\s?-\s?[\dkK]\b")
CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# +56 9 1234 5678 · 9 1234 5678 · +56 2 2345 6789 · 912345678
TELEFONO = re.compile(r"(?<![\w.])(?:\+?56[\s-]?)?\d(?:[\s-]?\d){7,8}(?![\w.])")
# Líneas con pinta de dirección: "Av. Providencia 1234", "Calle Los Aromos 77", "depto 56"
DIRECCION = re.compile(
    r"(?i)\b(?:calle|av\.?|avenida|pasaje|psje\.?|camino|depto\.?|dpto\.?|block|villa|poblaci[oó]n)\b"
    r"[^\n]*?\d{1,5}"
)


def _limpiar_linea(linea: str) -> str:
    if DIRECCION.search(linea):
        return "[DIRECCIÓN]"
    return linea


def limpiar_datos_personales(texto: str) -> str:
    texto = CORREO.sub("[CORREO]", texto)
    texto = RUT.sub("[RUT]", texto)
    texto = TELEFONO.sub("[TELÉFONO]", texto)
    return "\n".join(_limpiar_linea(l) for l in texto.splitlines())


def nombre_de_pila(nombre_completo: str) -> str:
    partes = nombre_completo.split()
    return partes[0] if partes else ""

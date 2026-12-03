"""Herramientas (tools) que el LLM puede llamar por su cuenta.

Tool calling = el modelo no adivina: cuando necesita un dato, pide ejecutar
una función nuestra, recibe el resultado y sigue razonando con él.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .perfil import DESCRIPCION_NIVEL, Perfil
from .rag import Buscador


@dataclass
class Herramienta:
    nombre: str
    descripcion: str
    parametros: dict  # JSON Schema de los argumentos
    funcion: Callable[..., Any]


def crear_herramientas(perfil: Perfil, buscador: Buscador) -> list[Herramienta]:
    def buscar_en_cv(consulta: str) -> list[str]:
        return [str(f) for f in buscador.buscar(consulta, k=4)] or ["Sin resultados en el CV."]

    def verificar_habilidad(habilidad: str) -> dict:
        h = perfil.buscar(habilidad)
        if h is None:
            return {
                "habilidad": habilidad,
                "nivel": "desconocido",
                "instruccion": "No está en el perfil. Trátala como SIN experiencia: no la afirmes.",
            }
        return {"habilidad": h.nombre, "nivel": h.nivel, "significa": DESCRIPCION_NIVEL[h.nivel]}

    return [
        Herramienta(
            nombre="buscar_en_cv",
            descripcion="Busca en el CV de Bastián los fragmentos más relevantes para una consulta. "
                        "Úsala para encontrar ejemplos concretos y cifras reales.",
            parametros={
                "type": "object",
                "properties": {"consulta": {"type": "string", "description": "Qué buscar, ej. 'automatización con Python'"}},
                "required": ["consulta"],
            },
            funcion=buscar_en_cv,
        ),
        Herramienta(
            nombre="verificar_habilidad",
            descripcion="Indica el nivel real de Bastián en una tecnología o habilidad "
                        "(profesional, proyecto, academico, basico, ninguna o desconocido). "
                        "Llámala SIEMPRE antes de mencionar una tecnología en la respuesta.",
            parametros={
                "type": "object",
                "properties": {"habilidad": {"type": "string", "description": "Ej. 'Angular', 'SQL Server'"}},
                "required": ["habilidad"],
            },
            funcion=verificar_habilidad,
        ),
    ]


def ejecutar(herramientas: list[Herramienta], nombre: str, argumentos: dict) -> Any:
    for h in herramientas:
        if h.nombre == nombre:
            try:
                return h.funcion(**argumentos)
            except TypeError as e:
                return {"error": f"Argumentos inválidos: {e}"}
    return {"error": f"La herramienta {nombre} no existe."}

from pathlib import Path

import pytest

from app.asistente import Asistente
from app.llm import Resultado
from app.perfil import Perfil
from app.rag import crear_buscador

DATA = Path(__file__).resolve().parent.parent / "data"


class LLMFalso:
    """Devuelve respuestas prefijadas, en orden. Sirve para probar sin API."""

    def __init__(self, respuestas, json_respuestas=None):
        self.respuestas = list(respuestas)
        self.json_respuestas = list(json_respuestas or [])
        self.mensajes = []

    def generar(self, sistema, mensaje, herramientas):
        self.mensajes.append(mensaje)
        return Resultado(self.respuestas.pop(0))

    def generar_json(self, sistema, mensaje, esquema):
        self.mensajes.append(mensaje)
        return self.json_respuestas.pop(0)


@pytest.fixture
def perfil():
    return Perfil.desde_yaml(DATA / "perfil.yaml")


@pytest.fixture
def buscador():
    return crear_buscador(DATA / "cv.md")


@pytest.fixture
def asistente_con(perfil, buscador):
    def _crear(respuestas):
        return Asistente(perfil, buscador, LLMFalso(respuestas))
    return _crear

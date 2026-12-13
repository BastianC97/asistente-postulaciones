"""RAG sobre el CV: lo parte en fragmentos y recupera los más relevantes.

Dos formas de buscar:
- Con embeddings de Gemini (búsqueda semántica: entiende que "automatización
  de navegador" se parece a "Playwright").
- Sin API key, con BM25 (búsqueda por palabras), para que los tests y la demo
  funcionen igual.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

from .perfil import normalizar

Embedder = Callable[[list[str]], list[list[float]]]


@dataclass
class Fragmento:
    seccion: str
    texto: str

    def __str__(self) -> str:
        return f"[{self.seccion}] {self.texto}"


def fragmentar_markdown(md: str) -> list[Fragmento]:
    """Un fragmento por viñeta o párrafo, recordando a qué sección pertenece."""
    fragmentos, seccion = [], "General"
    for linea in md.splitlines():
        linea = linea.strip()
        if not linea:
            continue
        if linea.startswith("# "):  # título del CV: nombre y contacto no sirven como evidencia
            seccion = None
            continue
        if linea.startswith("#"):
            seccion = linea.lstrip("#").strip()
            continue
        if seccion is None:
            continue
        fragmentos.append(Fragmento(seccion, linea.lstrip("-* ").strip()))
    return fragmentos


STOPWORDS = set("de la el en y a los las del con por para un una que se al lo como su sus o mas sobre".split())


def _tokens(texto: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9#+]+(?:\.[a-z0-9]+)*", normalizar(texto)) if t not in STOPWORDS]


def _raiz(t: str) -> str:
    """Raíz simple: 'descargas' y 'descarga' quedan iguales ('descar')."""
    return t[:6] if len(t) > 6 and t.isalpha() else t


class Buscador(Protocol):
    def buscar(self, consulta: str, k: int = 4) -> list[Fragmento]: ...


class BuscadorBM25:
    """Búsqueda léxica clásica. Sin dependencias ni API."""

    def __init__(self, fragmentos: list[Fragmento], k1: float = 1.5, b: float = 0.75):
        self.fragmentos = fragmentos
        self.docs = [[_raiz(t) for t in _tokens(f"{f.seccion} {f.texto}")] for f in fragmentos]
        # La experiencia real pesa más que una lista de habilidades o un curso.
        self.bonus = [1.5 if f.seccion.startswith(("Experiencia", "Proyectos")) else 1.0 for f in fragmentos]
        self.k1, self.b = k1, b
        self.prom = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def _puntaje(self, consulta: list[str], doc: list[str]) -> float:
        tf = Counter(doc)
        s = 0.0
        for t in consulta:
            if t in tf:
                f = tf[t]
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(doc) / self.prom))
        return s

    def buscar(self, consulta: str, k: int = 4) -> list[Fragmento]:
        q = [_raiz(t) for t in _tokens(consulta)]
        puntajes = [(self._puntaje(q, d) * self.bonus[i], i) for i, d in enumerate(self.docs)]
        mejores = sorted((p for p in puntajes if p[0] > 0), reverse=True)[:k]
        return [self.fragmentos[i] for _, i in mejores]


class BuscadorEmbeddings:
    """Búsqueda semántica: compara vectores con similitud coseno."""

    def __init__(self, fragmentos: list[Fragmento], embedder: Embedder):
        self.fragmentos = fragmentos
        self.embedder = embedder
        self.vectores = embedder([str(f) for f in fragmentos])

    @staticmethod
    def _coseno(a: list[float], b: list[float]) -> float:
        num = sum(x * y for x, y in zip(a, b))
        den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
        return num / den if den else 0.0

    def buscar(self, consulta: str, k: int = 4) -> list[Fragmento]:
        q = self.embedder([consulta])[0]
        orden = sorted(range(len(self.vectores)), key=lambda i: self._coseno(q, self.vectores[i]), reverse=True)
        return [self.fragmentos[i] for i in orden[:k]]


def crear_buscador(ruta_cv: str | Path, embedder: Embedder | None = None) -> Buscador:
    fragmentos = fragmentar_markdown(Path(ruta_cv).read_text(encoding="utf-8"))
    if embedder is not None:
        try:
            return BuscadorEmbeddings(fragmentos, embedder)
        except Exception as e:  # sin red, cuota agotada, etc.
            print(f"[rag] No se pudieron crear embeddings ({e}); uso BM25.")
    return BuscadorBM25(fragmentos)


def crear_buscador_desde_texto(texto: str) -> Buscador:
    """Buscador BM25 sobre el texto de un CV subido (sin embeddings, para no gastar cuota)."""
    return BuscadorBM25(fragmentar_markdown(texto or ""))

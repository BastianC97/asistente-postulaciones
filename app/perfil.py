"""Perfil de habilidades: la fuente de verdad de lo que sé y lo que no sé."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

NIVELES = ("profesional", "proyecto", "academico", "basico", "ninguna")

DESCRIPCION_NIVEL = {
    "profesional": "lo usó en un trabajo real",
    "proyecto": "lo usó en proyectos personales, no en un trabajo",
    "academico": "solo lo vio en la universidad o en cursos",
    "basico": "lo maneja a nivel básico",
    "ninguna": "no tiene experiencia",
}


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar 'Regresión' con 'regresion'."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in texto if not unicodedata.combining(c))


@dataclass
class Habilidad:
    nombre: str
    nivel: str
    alias: list[str] = field(default_factory=list)
    evidencia: str = ""

    @property
    def terminos(self) -> list[str]:
        return [self.nombre, *self.alias]

    def patron(self) -> re.Pattern:
        # Límites de palabra "a mano" porque términos como ".NET" o "C#" no
        # funcionan con \b. Así "Java" no hace match dentro de "JavaScript".
        opciones = sorted((re.escape(normalizar(t)) for t in self.terminos), key=len, reverse=True)
        return re.compile(r"(?<![\w.#+])(?:" + "|".join(opciones) + r")(?![\w#+]|\.\w)")


class Perfil:
    def __init__(self, habilidades: list[Habilidad], nombre: str = "", cargo_objetivo: str = "",
                 anios_experiencia: float = 0, trabajo_actual: str | None = None,
                 empleos: list[dict] | None = None):
        for h in habilidades:
            if h.nivel not in NIVELES:
                raise ValueError(f"Nivel inválido para {h.nombre}: {h.nivel}")
        self.habilidades = habilidades
        self.nombre = nombre
        self.cargo_objetivo = cargo_objetivo
        self.anios_experiencia = float(anios_experiencia or 0)
        self.trabajo_actual = trabajo_actual or None
        self.empleos = empleos or []
        self._patrones = [(h, h.patron()) for h in habilidades if h.terminos]

    @classmethod
    def desde_json(cls, d: dict) -> "Perfil":
        """Perfil a partir del JSON que confirma la persona en la página.

        `no_tengo` es una lista de textos: se convierten en habilidades de nivel "ninguna"."""
        habilidades = [
            Habilidad(h["nombre"], h.get("nivel", "basico"), list(h.get("alias") or []), h.get("evidencia", ""))
            for h in d.get("habilidades") or [] if str(h.get("nombre", "")).strip()
        ]
        habilidades += [Habilidad(n.strip(), "ninguna") for n in d.get("no_tengo") or [] if n and n.strip()]
        return cls(habilidades, d.get("nombre", ""), d.get("cargo_objetivo", ""),
                   d.get("anios_experiencia", 0), d.get("trabajo_actual"), d.get("empleos"))

    def a_json(self) -> dict:
        def h_json(h: Habilidad) -> dict:
            return {"nombre": h.nombre, "nivel": h.nivel, "alias": h.alias, "evidencia": h.evidencia}
        return {
            "nombre": self.nombre, "cargo_objetivo": self.cargo_objetivo,
            "anios_experiencia": self.anios_experiencia, "trabajo_actual": self.trabajo_actual,
            "empleos": self.empleos,
            # Las brechas con alias se quedan en "habilidades" para no perder sus alias.
            "habilidades": [h_json(h) for h in self.habilidades if h.nivel != "ninguna" or h.alias],
            "no_tengo": [h.nombre for h in self.habilidades if h.nivel == "ninguna" and not h.alias],
        }

    def con_brechas(self, brechas: list[Habilidad]) -> "Perfil":
        """Copia del perfil con habilidades extra que la persona NO tiene (las brechas de una oferta)."""
        existentes = {normalizar(t) for h in self.habilidades if h.nivel != "ninguna" for t in h.terminos}
        extra = []
        for b in brechas:
            if normalizar(b.nombre) in existentes:
                continue
            # Un alias de la brecha que coincide con algo que la persona SÍ tiene no debe bloquearlo
            # (ej. la oferta pide "SQL avanzado" con alias "sql" y la persona sabe SQL Server).
            extra.append(Habilidad(b.nombre, "ninguna", [a for a in b.alias if normalizar(a) not in existentes]))
        return Perfil(self.habilidades + extra, self.nombre, self.cargo_objetivo,
                      self.anios_experiencia, self.trabajo_actual, self.empleos)

    @classmethod
    def desde_yaml(cls, ruta: str | Path) -> "Perfil":
        datos = yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))
        return cls([Habilidad(**h) for h in datos["habilidades"]], datos.get("nombre", ""),
                   datos.get("cargo_objetivo", ""), datos.get("anios_experiencia", 0),
                   datos.get("trabajo_actual"), datos.get("empleos"))

    def buscar(self, termino: str) -> Habilidad | None:
        """Busca una habilidad por nombre o alias exacto."""
        t = normalizar(termino.strip())
        for h in self.habilidades:
            if any(normalizar(x) == t for x in h.terminos):
                return h
        # Si no es exacto, probamos si el término contiene una habilidad conocida
        encontradas = self.detectar(termino)
        return encontradas[0] if len(encontradas) == 1 else None

    def detectar(self, texto: str) -> list[Habilidad]:
        """Todas las habilidades del perfil que aparecen mencionadas en un texto."""
        t = normalizar(texto)
        return [h for h, p in self._patrones if p.search(t)]

    def sin_experiencia(self) -> list[Habilidad]:
        return [h for h in self.habilidades if h.nivel == "ninguna"]

    def resumen(self) -> str:
        """Texto corto con el perfil agrupado por nivel, para el prompt."""
        lineas = []
        for nivel in NIVELES:
            nombres = [h.nombre for h in self.habilidades if h.nivel == nivel]
            if nombres:
                lineas.append(f"- {nivel} ({DESCRIPCION_NIVEL[nivel]}): {', '.join(nombres)}")
        return "\n".join(lineas)

"""Extracción con IA usando salida JSON: CV -> perfil, oferta -> requisitos.

La IA propone; el código normaliza (niveles válidos, campos por defecto, límites)
y la persona revisa el perfil antes de usarlo.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

from .llm import LLM
from .perfil import NIVELES, Perfil, normalizar
from .privacidad import limpiar_datos_personales, nombre_de_pila

MAX_CARACTERES_CV = 20000
MAX_ALIAS = 5
MAX_REQUISITOS = 15
NIVELES_VALIDOS = [n for n in NIVELES if n != "ninguna"]

ESQUEMA_PERFIL = {
    "type": "object",
    "properties": {
        "nombre": {"type": "string"},
        "cargo_objetivo": {"type": "string"},
        "anios_experiencia": {"type": "number"},
        "trabajo_actual": {"type": "string", "description": "vacío si hoy no trabaja"},
        "empleos": {"type": "array", "items": {"type": "object", "properties": {
            "cargo": {"type": "string"}, "empresa": {"type": "string"}, "desde": {"type": "string"},
            "hasta": {"type": "string"}, "logros": {"type": "array", "items": {"type": "string"}}}}},
        "habilidades": {"type": "array", "items": {"type": "object", "properties": {
            "nombre": {"type": "string"}, "nivel": {"type": "string", "enum": NIVELES_VALIDOS},
            "alias": {"type": "array", "items": {"type": "string"}}, "evidencia": {"type": "string"}},
            "required": ["nombre", "nivel"]}},
    },
    "required": ["habilidades"],
}

ESQUEMA_REQUISITOS = {
    "type": "object",
    "properties": {"requisitos": {"type": "array", "items": {"type": "object", "properties": {
        "nombre": {"type": "string"}, "alias": {"type": "array", "items": {"type": "string"}},
        "importancia": {"type": "string", "enum": ["obligatorio", "deseable"]},
        "habilidad": {"type": "string", "description": "vacío si no la tiene"}}, "required": ["nombre", "importancia"]}}},
    "required": ["requisitos"],
}

SISTEMA_PERFIL = """Lees CVs de personas de cualquier rubro en Chile y armas su perfil laboral en JSON.
Reglas:
- Usa SOLO lo que dice el CV. No inventes habilidades, empresas, fechas ni cifras.
- Nivel según la evidencia: si lo hizo en un trabajo -> "profesional"; en práctica, voluntariado o proyecto
  propio -> "proyecto"; solo en estudios o cursos -> "academico"; si el CV lo menciona sin evidencia -> "basico".
- anios_experiencia: suma aproximada de los años trabajados según las fechas del CV (número, ej. 1.5).
- trabajo_actual: la empresa donde trabaja hoy si el CV dice "actual" o "presente"; si no, texto vacío.
- Logros: copia cifras solo si aparecen en el CV.
- Para cada habilidad da de 2 a 5 alias cortos (sinónimos en español y en inglés) con los que podría
  aparecer en una oferta. Evita palabras demasiado comunes como alias.
- Máximo 25 habilidades, las más relevantes para el trabajo."""

SISTEMA_REQUISITOS = """Lees ofertas de trabajo de cualquier rubro y extraes sus requisitos en JSON.
- Máximo 15 requisitos concretos (conocimientos, experiencia, certificaciones, licencias, herramientas).
  No incluyas cualidades genéricas como "proactivo" o "trabajo en equipo".
- importancia: "obligatorio" si la oferta lo exige; "deseable" si dice deseable, valorable o plus.
- Para cada requisito da un nombre corto y de 2 a 5 alias (sinónimos en español e inglés).
- habilidad: si la persona tiene una habilidad que cubre ese requisito, escribe EXACTAMENTE el nombre de esa
  habilidad tal como aparece en la lista; si no la tiene, texto vacío. No relaciones cosas parecidas pero distintas."""


@dataclass
class Requisito:
    nombre: str
    alias: list[str] = field(default_factory=list)
    importancia: Literal["obligatorio", "deseable"] = "obligatorio"
    habilidad: str | None = None

    def como_dict(self) -> dict:
        return asdict(self)


def _alias(valor) -> list[str]:
    return [str(a).strip() for a in (valor or []) if str(a).strip()][:MAX_ALIAS]


def _normalizar_perfil(d: dict) -> dict:
    habilidades = []
    for h in d.get("habilidades") or []:
        nombre = str(h.get("nombre") or "").strip()
        if not nombre:
            continue
        nivel = h.get("nivel") if h.get("nivel") in NIVELES_VALIDOS else "basico"
        habilidades.append({"nombre": nombre, "nivel": nivel, "alias": _alias(h.get("alias")),
                            "evidencia": str(h.get("evidencia") or "")[:200]})
    try:
        anios = max(0.0, round(float(d.get("anios_experiencia") or 0), 1))
    except (TypeError, ValueError):
        anios = 0.0
    empleos = [e for e in (d.get("empleos") or []) if isinstance(e, dict)]
    return {
        "nombre": nombre_de_pila(str(d.get("nombre") or "")),
        "cargo_objetivo": str(d.get("cargo_objetivo") or ""),
        "anios_experiencia": anios,
        "trabajo_actual": (str(d["trabajo_actual"]).strip() or None) if d.get("trabajo_actual") else None,
        "empleos": empleos,
        "habilidades": habilidades,
        "no_tengo": [],
    }


def preparar_cv(texto_cv: str) -> tuple[str, list[str]]:
    """Limpia datos personales y recorta el CV. Devuelve el texto listo para la IA y los avisos."""
    avisos = []
    texto = limpiar_datos_personales(texto_cv.strip())
    if len(texto) > MAX_CARACTERES_CV:
        texto = texto[:MAX_CARACTERES_CV]
        avisos.append("Tu CV era muy largo; usamos los primeros 20.000 caracteres.")
    return texto, avisos


def perfil_desde_cv(llm: LLM, texto_cv: str) -> tuple[Perfil, list[str]]:
    texto, avisos = preparar_cv(texto_cv)
    crudo = llm.generar_json(SISTEMA_PERFIL, f"CV:\n{texto}", ESQUEMA_PERFIL)
    return Perfil.desde_json(_normalizar_perfil(crudo if isinstance(crudo, dict) else {})), avisos


def requisitos_de_oferta(llm: LLM, oferta: str, perfil: Perfil) -> list[Requisito]:
    nombres = [h.nombre for h in perfil.habilidades if h.nivel != "ninguna"]
    mensaje = (f"Habilidades de la persona (usa estos nombres exactos):\n- " + "\n- ".join(nombres or ["(ninguna)"])
               + f"\n\nOferta:\n{limpiar_datos_personales(oferta)[:MAX_CARACTERES_CV]}")
    crudo = llm.generar_json(SISTEMA_REQUISITOS, mensaje, ESQUEMA_REQUISITOS)
    validos = {normalizar(n): n for n in nombres}
    requisitos = []
    for r in (crudo.get("requisitos") if isinstance(crudo, dict) else None) or []:
        nombre = str(r.get("nombre") or "").strip()
        if not nombre:
            continue
        habilidad = validos.get(normalizar(str(r.get("habilidad") or "")))
        importancia = r.get("importancia") if r.get("importancia") in ("obligatorio", "deseable") else "deseable"
        requisitos.append(Requisito(nombre, _alias(r.get("alias")), importancia, habilidad))
    return requisitos[:MAX_REQUISITOS]

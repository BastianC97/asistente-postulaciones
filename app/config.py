"""Configuración leída desde variables de entorno o un archivo .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _cargar_env(ruta: Path) -> None:
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            clave, valor = linea.split("=", 1)
            os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


@dataclass
class Config:
    api_key: str | None
    modelo: str
    modelo_embeddings: str
    ruta_cv: Path
    ruta_perfil: Path
    max_anios: float

    @classmethod
    def cargar(cls) -> "Config":
        _cargar_env(RAIZ / ".env")
        return cls(
            api_key=os.getenv("GEMINI_API_KEY") or None,
            modelo=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            modelo_embeddings=os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001"),
            ruta_cv=Path(os.getenv("CV_PATH", RAIZ / "data" / "cv.md")),
            ruta_perfil=Path(os.getenv("PERFIL_PATH", RAIZ / "data" / "perfil.yaml")),
            max_anios=float(os.getenv("MAX_ANIOS_EXPERIENCIA", "1.5")),
        )
